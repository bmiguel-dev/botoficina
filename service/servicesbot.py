import unicodedata
import re
import os
import logging
from typing import Any, Optional
import httpx
from dotenv import load_dotenv
from rapidfuzz import fuzz

from repositorio.repositorio import BotRepository
from cache import get_cached_parts_car, set_cached_parts,  mark_bot_sent_message
from utils import PlacaNaoEncontradaError, NenhumaPecaEncontrada, RepositorioFalhouError

logger = logging.getLogger(__name__)
load_dotenv()


class WhatsAppParserService:
    """Serviço puro de parsing em memória (CPU-only): permanece síncrono."""

    @staticmethod
    def _extract_digits(jid: str) -> str:
        """Extrai apenas o número base de JIDs como '5527999998888:14@s.whatsapp.net'."""
        if not jid:
            return ""
        return jid.split("@")[0].split(":")[0]

    def get_data_message(self, payload: dict) -> tuple[Optional[dict], bool]:
        """Retorna (data, is_from_me).
        Se for mensagem própria fora do self-chat (ex: dono atendendo cliente), descarta."""
        try:
            evento = str(payload.get("event", "")).lower()
            if evento != "messages.upsert":
                logger.info("Webhook ignorado (evento '%s' não é nova mensagem)", evento)
                return None, False

            data: dict = payload.get("data", {})
            key: dict = data.get("key", {})

            remote_jid = key.get("remoteJid", "")
            if not remote_jid or "@g.us" in remote_jid or "status@broadcast" in remote_jid:
                logger.info("Webhook ignorado (grupo ou status)")
                return None, False

            from_me = bool(key.get("fromMe", False))
            if from_me:
                owner_num = self._extract_digits(payload.get("sender", ""))
                remote_num = self._extract_digits(key.get("remoteJidAlt") or remote_jid)

                # Garante que o dono está mandando mensagem para si mesmo, e não para um cliente
                if owner_num and remote_num != owner_num:
                    logger.info("Webhook ignorado (mensagem manual do dono para terceiro)")
                    return None, False

                return data, True

            return data, False
        except (AttributeError, TypeError):
            return None, False

    def get_message(self, data: Optional[dict]) -> Optional[str]:
        try:
            if not data:
                return None

            mensagem: dict = data.get("message", {})
            texto = (
                mensagem.get("conversation")
                or mensagem.get("extendedTextMessage", {}).get("text")
            )
            return str(texto) if texto else None
        except (KeyError, IndexError, TypeError, AttributeError):
            return None

    def get_number(self, data: Optional[dict]) -> Optional[str]:
        try:
            if not data:
                return None

            key: dict = data.get("key", {})
            remote_jid_alt: str = key.get("remoteJidAlt") or ""
            remote_jid: str = key.get("remoteJid") or ""

            if "@s.whatsapp.net" in remote_jid_alt:
                return remote_jid_alt.split("@")[0].split(":")[0]

            if "@s.whatsapp.net" in remote_jid:
                return remote_jid.split("@")[0].split(":")[0]

            if "@lid" in remote_jid:
                return remote_jid

        except (KeyError, IndexError, AttributeError, TypeError):
            return None

        return None

    
class MessageAnalyzerService:
    def __init__(self, repositorio: BotRepository):
        self._repositorio = repositorio

    def _get_normal_text(self, texto: str) -> str:
        if not texto:
            return ""
        try:
            texto = texto.upper().strip()
            texto_normalizado = unicodedata.normalize("NFD", texto)
            return "".join(c for c in texto_normalizado if not unicodedata.combining(c))
        except Exception:
            return ""

    def get_licence_plate(self, texto: str) -> Optional[str]:
        texto_normalizado = self._get_normal_text(texto=texto).replace("-", "")
        if not texto_normalizado:
            return None
        padrao_placa = r'[A-Z]{3}-?[0-9][A-Z0-9][0-9]{2}'
        try:
            match = re.search(padrao_placa, texto_normalizado)
            return match.group(0) if match else None
        except Exception:
            return None

    PALAVRAS_IGNORADAS = {"DE", "DO", "DA", "DOS", "DAS", "E", "O", "A", "OS", "AS", "UM", "UMA", "PARA", "PRA", "COM"}
    SIMILARIDADE_PALAVRA = 85
    PONTOS_MINIMOS_PECA = 0.9

    def _useful_words(self, texto: str) -> list[str]:
        texto_normalizado = self._get_normal_text(texto=texto)
        palavras = re.findall(r"[A-Z0-9]+", texto_normalizado)
        return [p for p in palavras if len(p) >= 2 and p not in self.PALAVRAS_IGNORADAS]

    def _similar_words(self, a: str, b: str) -> bool:
        return a == b or fuzz.ratio(a, b) >= self.SIMILARIDADE_PALAVRA

    async def get_parts_car(self, texto: str, id_modelo_carro: int) -> list[str]:
        """[ASYNC + REDIS] Tenta ler o catálogo de peças do Redis; se não existir,
        busca no PostgreSQL de forma assíncrona e salva no cache por 1 hora."""
        try:
            pecas = await get_cached_parts_car(id_modelo_carro)
            if pecas is None:
                pecas = await self._repositorio.get_name_parts(id_modelo_carro=id_modelo_carro)
                if pecas:
                    await set_cached_parts(id_modelo_carro, pecas)
        except Exception as e:
            raise RepositorioFalhouError(f"Erro ao buscar catálogo de peças: {str(e)}")

        palavras_mensagem = set(self._useful_words(texto))
        if not palavras_mensagem or not pecas:
            return []

        palavras_por_peca = {peca: self._useful_words(peca) for peca in pecas}

        pecas_encontradas = []
        for peca, palavras_peca in palavras_por_peca.items():
            pontos = 0.0
            for palavra_peca in palavras_peca:
                if not any(self._similar_words(palavra_peca, pm) for pm in palavras_mensagem):
                    continue
                pecas_com_a_palavra = sum(
                    1
                    for outras in palavras_por_peca.values()
                    if any(self._similar_words(palavra_peca, o) for o in outras)
                )
                pontos += 1 / pecas_com_a_palavra

            if pontos >= self.PONTOS_MINIMOS_PECA:
                pecas_encontradas.append(peca)

        return pecas_encontradas

    async def get_client(self, placa: str) -> dict[str, Any]:
        """[ASYNC] Consulta o cliente no PostgreSQL sem travar outras requisições."""
        try:
            cliente = await self._repositorio.get_client_by_license_plate(placa=placa)
            if not cliente:
                raise PlacaNaoEncontradaError
            return cliente
        except PlacaNaoEncontradaError:
            raise PlacaNaoEncontradaError(f"O veículo de placa {placa} não possui cadastro ativo.")
        except Exception as e:
            raise RepositorioFalhouError(f"Falha de infraestrutura ao buscar cliente: {str(e)}")


class QuoteCalculationService:
    def __init__(self, repositorio: BotRepository):
        self._repositorio = repositorio

    async def calculate_budget(self, id_modelo_carro: int, pecas_encontradas: list[str]) -> list[dict[str, Any]]:
        """[ASYNC] Busca preços e estoque no banco de forma assíncrona e calcula o orçamento."""
        dados_pecas = await self._repositorio.get_parts_quote(
            id_modelo_carro=id_modelo_carro,
            nome_pecas=pecas_encontradas
        )
        if len(dados_pecas) == 0:
            raise NenhumaPecaEncontrada

        pecas_valores = []
        for peca in dados_pecas:
            estoque = peca['estoque']
            nome_peca = peca['nome_peca']
            valor = peca['valor']
            desconto = peca['desconto_par']
            quantidade_carro = peca['quantidade_por_carro']

            valor_descontado_peca = (valor * desconto) / 100
            valor_desconto = valor - valor_descontado_peca
            valor_final = valor_desconto * quantidade_carro
            valor_sem_desconto = valor * quantidade_carro
            estoque_vs_demanda = estoque // quantidade_carro

            pecas_valores.append(
                {
                    'peca': nome_peca,
                    'valor_descontado': valor_final,
                    'valor_nao_descontado': valor_sem_desconto,
                    'desconto': desconto,
                    'unidades_peca': quantidade_carro,
                    'estoque_vs_demanda': estoque_vs_demanda
                }
            )

        return pecas_valores


class WhatsAppSenderService:
    def __init__(self, http_client: Optional[httpx.AsyncClient] = None):
        self._http_client = http_client
        self._api_url = os.getenv("EVOLUTION_API_URL", "").rstrip("/")
        self._api_key = os.getenv("EVOLUTION_API_KEY")
        self._instance = os.getenv("EVOLUTION_INSTANCE")
        self._base_url = f"{self._api_url}/message/sendText/{self._instance}"

    def _validate_config(self) -> None:
        if not self._api_url or not self._api_key or not self._instance:
            raise RuntimeError(
                "EVOLUTION_API_URL, EVOLUTION_API_KEY e EVOLUTION_INSTANCE precisam estar configurados"
            )
        
    def _format_terminal_receipt(self, orcamentos: list[dict[str, Any]]) -> str:
        self._validate_config()
        def _brl(valor: float) -> str:
            return f"{float(valor):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
        linhas = ["🔧 *ORÇAMENTO AUTO PEÇAS*", ""]
        total_geral = 0.0
        total_geral_s = 0.0

        for idx, item in enumerate(orcamentos, start=1):
            peca: str = item["peca"].upper()
            quantidade = item["unidades_peca"]
            valor = float(item["valor_descontado"])
            valor_s = float(item["valor_nao_descontado"])
            estoque = item["estoque_vs_demanda"]

            total_geral += valor
            total_geral_s += valor_s

            linhas.extend([
                f"*{idx}. {peca}*",
                f"• Qtd: {quantidade} un. | Estoque: p/ {estoque} carro(s)",
                f"• Sem desconto: R$ {_brl(valor_s)}",
                f"• Com desconto: *R$ {_brl(valor)}*",
                "",
            ])

        linhas.extend([
            "───────────────",
            "*TOTAL POR CARRO*",
            f"Sem desconto: R$ {_brl(total_geral_s)}",
            f"Com desconto: *R$ {_brl(total_geral)}*",
            "",
            "_Descontos aplicados na compra de peças para mais de um carro._",
        ])

        return "\n".join(linhas)

        

    async def _post_message(self, client: httpx.AsyncClient, payload: dict, headers: dict) -> bool:
        try:
            response = await client.post(
                self._base_url,
                json=payload,
                headers=headers,
                timeout=10.0
            )
            response.raise_for_status()

            resp_data = response.json()
            sent_id = (resp_data.get("key") or {}).get("id")
            if sent_id:
                await mark_bot_sent_message(sent_id)

            return True
        except httpx.HTTPStatusError as e:
            logger.error("Evolution API recusou o envio (HTTP %s): %s", e.response.status_code, e.response.text)
            return False
        except httpx.RequestError as e:
            logger.error("Falha de rede ao contatar a Evolution API: %s", e)
            return False

    async def send_text(self, numero: str, texto: str) -> bool:
        """[ASYNC + HTTPX] Envia texto simples (usado pelos menus do AdminService)."""
        self._validate_config()

        headers = {
            "apikey": self._api_key,
            "Content-Type": "application/json"
        }
        payload = {
            "number": numero,
            "text": texto
        }

        if self._http_client is not None:
            return await self._post_message(self._http_client, payload, headers)

        async with httpx.AsyncClient() as temp_client:
            return await self._post_message(temp_client, payload, headers)

    async def send_budget(self, numero_cliente: str, orcamentos: list[dict[str, Any]]) -> bool:
        """[ASYNC + HTTPX] Envia o orçamento reaproveitando o pool de conexões HTTP."""
        texto_formatado = self._format_terminal_receipt(orcamentos)
        return await self.send_text(numero=numero_cliente, texto=texto_formatado)