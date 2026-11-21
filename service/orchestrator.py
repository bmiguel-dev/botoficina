import logging
from service.servicesbot import (
    WhatsAppParserService,
    MessageAnalyzerService,
    QuoteCalculationService,
    WhatsAppSenderService,
)
from service.admin_service import AdminService
from cache import get_admin_state
from utils import PlacaNaoEncontradaError, NenhumaPecaEncontrada

logger = logging.getLogger(__name__)


def _hide_number(numero: str) -> str:
    if not numero or len(numero) < 8:
        return "****"
    return f"{numero[:4]}{'*' * (len(numero) - 8)}{numero[-4:]}"


class BotOrchestrator:
    def __init__(
        self,
        parser: WhatsAppParserService,
        analyzer: MessageAnalyzerService,
        calculator: QuoteCalculationService,
        sender: WhatsAppSenderService,
        admin_service: AdminService,
    ):
        self._parser = parser
        self._analyzer = analyzer
        self._calculator = calculator
        self._sender = sender
        self._admin = admin_service

    async def process_webhook(self, body: dict) -> None:
        try:
            mensagem, is_from_me = self._parser.get_data_message(body)
            mensagem_texto = self._parser.get_message(mensagem)
            numero_remetente = self._parser.get_number(mensagem)

            if not mensagem_texto or not numero_remetente:
                logger.info("Webhook ignorado (mensagem sem texto válido)")
                return

            numero_log = _hide_number(numero_remetente)

            # Caminho ADMIN: entra se digitou /admin OU se já existe sessão ADM ativa no Redis
            if is_from_me:
                texto_limpo = mensagem_texto.strip()
                eh_comando_admin = texto_limpo.lower().startswith("/admin")
                estado_atual = await get_admin_state(numero_remetente)

                if eh_comando_admin or estado_atual is not None:
                    await self._admin.handle_message(
                        numero_admin=numero_remetente,
                        texto=texto_limpo,
                        estado_atual=estado_atual,
                        forcar_menu=eh_comando_admin,
                    )
                return

            # Caminho CLIENTE (fluxo padrão de orçamento)
            logger.info("Mensagem recebida de %s", numero_log)

            placa_carro = self._analyzer.get_licence_plate(mensagem_texto)
            if not placa_carro:
                logger.info("Mensagem de %s sem placa; nenhum orçamento gerado", numero_log)
                return

            dados_cliente = await self._analyzer.get_client(placa=placa_carro)
            modelo_carro = dados_cliente["id_modelo_carro_c"]

            pecas_carro = await self._analyzer.get_parts_car(
                texto=mensagem_texto,
                id_modelo_carro=modelo_carro,
            )
            logger.info("Peças identificadas para %s: %s", numero_log, pecas_carro)
            if not pecas_carro:
                logger.info("Nenhuma peça reconhecida na mensagem de %s; nenhum orçamento gerado", numero_log)
                return

            calculos_orcamento = await self._calculator.calculate_budget(
                id_modelo_carro=modelo_carro,
                pecas_encontradas=pecas_carro,
            )

            enviado = await self._sender.send_budget(
                numero_cliente=numero_remetente,
                orcamentos=calculos_orcamento,
            )
            if enviado:
                logger.info("Orçamento enviado para %s", numero_log)
            else:
                logger.error("Orçamento calculado mas NÃO enviado para %s", numero_log)

        except (PlacaNaoEncontradaError, NenhumaPecaEncontrada) as e:
            logger.warning("Orçamento não gerado: %s: %s", type(e).__name__, e)
        except Exception:
            logger.exception("Erro inesperado ao processar o webhook")