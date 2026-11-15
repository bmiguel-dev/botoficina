import logging

from fastapi import APIRouter, Request, Depends

from service.servicesbot import *
from utils import PlacaNaoEncontradaError, NenhumaPecaEncontrada
from depends import *

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/webhook", tags=['Bot_Mensagens'])

# [EVOLUTION API] Removidos VERIFY_TOKEN e a rota @router.get("") (verificar_webhook),
# pois a Evolution API não exige handshake de desafio GET como a Meta Cloud API.


def _hide_number(numero: str) -> str:
    """5527999998888 -> 5527*****8888 (o log não deve guardar o telefone inteiro do cliente)."""
    if not numero or len(numero) < 8:
        return "****"
    return f"{numero[:4]}{'*' * (len(numero) - 8)}{numero[-4:]}"


@router.post("")
async def get_message(
    request: Request,
    extrair_mensagem: WhatsAppParserService = Depends(WhatsAppParserService),
    analisar_mensagem: MessageAnalyzerService = Depends(get_service_message_analyzer_service),
    calculos_mensagem: QuoteCalculationService = Depends(get_service_quote_calculation_service),
    entregar_mensagem: WhatsAppSenderService = Depends(WhatsAppSenderService)
):
    """
    Orquestrador da Conversa.
    A Evolution API envia um POST para cá a cada evento configurado no webhook.
    Sempre devolvemos 200 para evitar reenvios desnecessários.
    """
    body : dict = await request.json()
    # [EVOLUTION API] Log atualizado para identificar o payload da Evolution
    logger.info("=== PAYLOAD DA EVOLUTION API ===\n%s", body)
    
    try:
        # [EVOLUTION API] 1. Filtra o tipo de evento antes de tentar extrair texto/número.
        # Eventos como 'messages.update' (recibos DELIVERY_ACK e READ) não trazem mensagem nova.
        evento : str = body.get("event") or ""
        if evento not in ("messages.upsert", "MESSAGES_UPSERT"):
            logger.info("Webhook ignorado (evento '%s' não é nova mensagem)", evento)
            return {"status": "ok"}

        # [EVOLUTION API] 2. Descarta mensagens enviadas pela própria instância (fromMe),
        # mensagens de grupos (@g.us) e atualizações de status (status@broadcast).
        data = body.get("data") or {}
        key = data.get("key") or {}
        remote_jid = str(key.get("remoteJid") or "")

        if key.get("fromMe") or remote_jid.endswith("@g.us") or remote_jid == "status@broadcast":
            logger.info("Webhook ignorado (mensagem própria, grupo ou status)")
            return {"status": "ok"}

        # Tenta extrair texto e número pelo parser padrão (WhatsAppParserService)
        mensagem_texto = extrair_mensagem.get_message(body)
        numero_cliente = extrair_mensagem.get_number(body)
        

        # [EVOLUTION API] 3. Fallback para contatos com Linked ID (@lid):
        # Se o WhatsAppParserService retornar None por esperar apenas '@s.whatsapp.net',
        # primeiro verifica se a Evolution enviou o número real em 'remoteJidAlt';
        # caso contrário, preserva o próprio remoteJid (@lid) para permitir a resposta.
        if not numero_cliente and remote_jid:
            remote_jid_alt = key.get("remoteJidAlt") or ""
            if "@s.whatsapp.net" in remote_jid_alt:
                numero_cliente = remote_jid_alt.split("@")[0]
            elif "@s.whatsapp.net" in remote_jid:
                numero_cliente  = remote_jid.split("@")[0]
            elif "@lid" in remote_jid:
                numero_cliente = remote_jid

        # [EVOLUTION API] 4. Fallback para extração de texto (mensagem simples ou estendida)
        if not mensagem_texto:
            message_obj = data.get("message") or {}
            mensagem_texto = (
                message_obj.get("conversation")
                or (message_obj.get("extendedTextMessage") or {}).get("text")
            )

        # --- Bloco anterior mantido comentado para referência ---
        # Ignora eventos que não sejam texto de cliente (ex.: confirmação de leitura,
        # áudios/fotos, mensagens de grupo ou mensagens enviadas pelo próprio bot).
        # if not mensagem_texto or not numero_cliente:
        #     logger.info("Webhook ignorado (evento não textual, grupo, status ou mensagem própria)")
        #     return {"status": "ok"}
        # ------------------------------------------------------

        if not mensagem_texto or not numero_cliente:
            logger.info("Webhook ignorado (mensagem sem texto válido, ex.: áudio, imagem ou figurinha)")
            return {"status": "ok"}

        numero_log = _hide_number(numero_cliente)
        logger.info("Mensagem recebida de %s", numero_log)

        placa_carro = analisar_mensagem.get_licence_plate(mensagem_texto)
        if not placa_carro:
            logger.info("Mensagem de %s sem placa; nenhum orçamento gerado", numero_log)
            return {"status": "ok"}

        dados_cliente = analisar_mensagem.get_client(placa=placa_carro)
        modelo_carro = dados_cliente['id_modelo_carro_c']
        pecas_carro = analisar_mensagem.get_parts_car(texto=mensagem_texto, id_modelo_carro=modelo_carro)
        logger.info("Peças identificadas para %s: %s", numero_log, pecas_carro)
        if not pecas_carro:
            logger.info("Nenhuma peça reconhecida na mensagem de %s; nenhum orçamento gerado", numero_log)
            return {"status": "ok"}

        calculos_orcamento = calculos_mensagem.calculate_budget(
            id_modelo_carro=modelo_carro, pecas_encontradas=pecas_carro
        )
        enviado = await entregar_mensagem.send_budget(
            numero_cliente=numero_cliente, orcamentos=calculos_orcamento
        )
        if enviado:
            logger.info("Orçamento enviado para %s", numero_log)
        else:
            logger.error("Orçamento calculado mas NÃO enviado para %s", numero_log)

    except (PlacaNaoEncontradaError, NenhumaPecaEncontrada) as e:
        logger.warning("Orçamento não gerado: %s: %s", type(e).__name__, e)
    except Exception:
        logger.exception("Erro inesperado ao processar o webhook")

    return {"status": "ok"}