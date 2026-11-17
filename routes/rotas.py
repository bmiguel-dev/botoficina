import logging
from fastapi import APIRouter, Request, Depends

from service.servicesbot import (
    WhatsAppParserService,
    MessageAnalyzerService,
    QuoteCalculationService,
    WhatsAppSenderService,
)
from utils import PlacaNaoEncontradaError, NenhumaPecaEncontrada
from depends import (
    get_service_message_analyzer_service,
    get_service_quote_calculation_service,
    get_whatsapp_sender_service,
    validar_idempotencia,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/webhook", tags=['Bot_Mensagens'])


def _hide_number(numero: str) -> str:
    """5527999998888 -> 5527*****8888 (mascara o telefone nos logs por privacidade)."""
    if not numero or len(numero) < 8:
        return "****"
    return f"{numero[:4]}{'*' * (len(numero) - 8)}{numero[-4:]}"


# [REDIS] dependencies=[Depends(validar_idempotencia)] roda primeiro, antes de abrir conexão com o Postgres
@router.post("", dependencies=[Depends(validar_idempotencia)])
async def get_message(
    request: Request,
    extrair_mensagem: WhatsAppParserService = Depends(WhatsAppParserService),
    analisar_mensagem: MessageAnalyzerService = Depends(get_service_message_analyzer_service),
    calculos_mensagem: QuoteCalculationService = Depends(get_service_quote_calculation_service),
    # [HTTPX] Recebe o serviço já configurado com o pool de conexões HTTP compartilhado
    entregar_mensagem: WhatsAppSenderService = Depends(get_whatsapp_sender_service),
):
    """
    Orquestrador da Conversa (100% Assíncrono).
    Sempre devolve HTTP 200 para evitar retentativas desnecessárias da Evolution API.
    """
    body: dict = await request.json()
    logger.info("=== PAYLOAD DA EVOLUTION API ===\n%s", body)

    try:
        # 1. Parsing em memória (CPU pura -> síncrono)
        mensagem = extrair_mensagem.get_data_message(body)
        mensagem_texto = extrair_mensagem.get_message(mensagem)
        numero_cliente = extrair_mensagem.get_number(mensagem)

        if not mensagem_texto or not numero_cliente:
            logger.info("Webhook ignorado (mensagem sem texto válido, ex.: áudio, imagem ou figurinha)")
            return {"status": "ok"}

        numero_log = _hide_number(numero_cliente)
        logger.info("Mensagem recebida de %s", numero_log)

        placa_carro = analisar_mensagem.get_licence_plate(mensagem_texto)
        if not placa_carro:
            logger.info("Mensagem de %s sem placa; nenhum orçamento gerado", numero_log)
            return {"status": "ok"}

        # 2. [ASYNC] Consulta cliente no PostgreSQL sem bloquear outras requisições
        dados_cliente = await analisar_mensagem.get_client(placa=placa_carro)
        modelo_carro = dados_cliente['id_modelo_carro_c']

        # 3. [ASYNC + REDIS] Busca peças no cache Redis (ou Postgres) e aplica fuzzy matching
        pecas_carro = await analisar_mensagem.get_parts_car(
            texto=mensagem_texto,
            id_modelo_carro=modelo_carro
        )
        logger.info("Peças identificadas para %s: %s", numero_log, pecas_carro)
        if not pecas_carro:
            logger.info("Nenhuma peça reconhecida na mensagem de %s; nenhum orçamento gerado", numero_log)
            return {"status": "ok"}

        # 4. [ASYNC] Consulta valores/estoque no Postgres e calcula orçamento
        calculos_orcamento = await calculos_mensagem.calculate_budget(
            id_modelo_carro=modelo_carro,
            pecas_encontradas=pecas_carro
        )

        # 5. [ASYNC + HTTPX] Envia o orçamento pela Evolution API usando conexão HTTP persistente
        enviado = await entregar_mensagem.send_budget(
            numero_cliente=numero_cliente,
            orcamentos=calculos_orcamento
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