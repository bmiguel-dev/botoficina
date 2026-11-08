import logging
import os

from fastapi import APIRouter, Request, HTTPException, Query, Depends
from fastapi.responses import PlainTextResponse

from service.servicesbot import *
from utils import PlacaNaoEncontradaError, NenhumaPecaEncontrada
from depends import *

# Um logger por arquivo. O nome (__name__) aparece em cada linha do log
# e mostra de qual módulo veio a mensagem (ex.: "routes.rotas").
logger = logging.getLogger(__name__)

router = APIRouter(prefix="/webhook", tags=['Bot_Mensagens'])

# Variável de ambiente configurada no Render com a senha que você cadastrou no painel da Meta
VERIFY_TOKEN = os.getenv("META_VERIFY_TOKEN")


def _mascarar_numero(numero: str) -> str:
    """5527999998888 -> 5527*****8888 (o log não deve guardar o telefone inteiro do cliente)."""
    if not numero or len(numero) < 8:
        return "****"
    return f"{numero[:4]}{'*' * (len(numero) - 8)}{numero[-4:]}"


@router.get("")
async def verificar_webhook(
    mode: str = Query(None, alias="hub.mode"),  # avisa que esta conectando a api meta ao servidor
    token: str = Query(None, alias="hub.verify_token"),  # senha que vai cadastrar no painel meta e chega nessa variavel
    challenge: str = Query(None, alias="hub.challenge")  # numero aleatorio gerado pela meta e o servidor tem que devolver o mesmo numero
):
    """
    ROTA 1: Validação de Segurança da Meta.
    Quando você cadastra a URL do seu bot no painel de desenvolvedor,
    a Meta faz um GET imediato para garantir que o servidor é seu.
    """
    # Verifica se a Meta quer se inscrever (subscribe) e se a senha está correta
    if mode == "subscribe" and token == VERIFY_TOKEN:
        logger.info("Webhook verificado pela Meta com sucesso")
        # A Meta exige que você devolva APENAS o número do 'challenge' em texto puro.
        # Retornar um JSON aqui faria a validação falhar.
        return PlainTextResponse(content=challenge)

    # Se um invasor tentar bater nessa rota, bloqueamos com erro 403 (Proibido)
    logger.warning("Tentativa de verificação do webhook recusada (token inválido)")
    raise HTTPException(status_code=403, detail="Token de verificação inválido")


@router.post("")
async def receber_mensagem(
    request: Request,
    extrair_mensagem: WhatsAppParserService = Depends(WhatsAppParserService),
    analisar_mensagem: MessageAnalyzerService = Depends(get_service_message_analyzer_service),
    calculos_mensagem: QuoteCalculationService = Depends(get_service_quote_calculation_service),
    entregar_mensagem: WhatsAppSenderService = Depends(WhatsAppSenderService)
):
    """
    ROTA 2: O Orquestrador da Conversa.
    O webhook da Meta envia um POST para cá a cada interação do cliente.
    Sempre devolvemos 200: se devolvermos erro, a Meta reenvia a mesma mensagem.
    """
    body = await request.json()
    logger.info(f"=== PAYLOAD DA META ===\n {body}")
    try:
        mensagem_texto = extrair_mensagem.get_message(body)
        numero_cliente = extrair_mensagem.get_number(body)

        # A Meta também chama este endpoint para avisar "enviada/entregue/lida" e para
        # fotos/áudios. Não há o que orçar: sai aqui, sem consultar o banco nem gerar erro.
        if not mensagem_texto or not numero_cliente:
            logger.info("Webhook ignorado (status de entrega ou mensagem que não é texto)")
            return {"status": "ok"}

        numero_log = _mascarar_numero(numero_cliente)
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
        enviado = await entregar_mensagem.enviar_orcamento(
            numero_cliente=numero_cliente, orcamentos=calculos_orcamento
        )
        if enviado:
            logger.info("Orçamento enviado para %s", numero_log)
        else:
            logger.error("Orçamento calculado mas NÃO enviado para %s", numero_log)

    except (PlacaNaoEncontradaError, NenhumaPecaEncontrada) as e:
        # Situações esperadas do negócio (cliente sem cadastro, peça que não existe):
        # são avisos, não falhas do sistema.
        logger.warning("Orçamento não gerado: %s: %s", type(e).__name__, e)
    except Exception:
        # logger.exception grava a mensagem E o traceback completo (arquivo, linha, causa).
        logger.exception("Erro inesperado ao processar o webhook")

    return {"status": "ok"}