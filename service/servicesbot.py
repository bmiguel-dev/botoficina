import unicodedata
import re 
from dotenv import load_dotenv
from repositorio import BotRepository
from thefuzz import fuzz, process
from typing import Any, Optional
import httpx
import os
from utils import *
import logging

logger = logging.getLogger(__name__)
load_dotenv()


class WhatsAppParserService:
    # [EVOLUTION API] Método auxiliar para validar se o evento é uma mensagem recebida válida
    def _get_data_message(self, payload: dict) -> Optional[dict]:
        """Valida se o webhook da Evolution API é de uma nova mensagem recebida
        de um contato individual (ignora status, mensagens enviadas pelo próprio bot e grupos)."""
        try:
            # 1. Filtra apenas eventos de nova mensagem (messages.upsert)
            evento = str(payload.get("event", "")).lower()
            if evento != "messages.upsert":
                return None

            data : dict = payload.get("data", {})
            key : dict  = data.get("key", {})

            # 2. Evita loop infinito: ignora mensagens enviadas pelo próprio número do bot
            if key.get("fromMe", False):
                return None

            # 3. Ignora mensagens de grupos (@g.us) e status (status@broadcast)
            remote_jid = key.get("remoteJid", "")
            if not remote_jid or "@g.us" in remote_jid or "status@broadcast" in remote_jid:
                return None

            return data
        except (AttributeError, TypeError):
            return None

    def get_message(self, payload: dict) -> Optional[str]:
        """Percorre o payload do webhook da Evolution API (v2) e extrai o texto da mensagem."""
        try:
            # [EVOLUTION API] Substitui a árvore entry -> changes -> value da Meta
            data = self._get_data_message(payload)
            if not data:
                return None

            mensagem = data.get("message", {})

            # [EVOLUTION API] Texto simples vem em 'conversation'; respostas/citações
            # ou mensagens com preview de link vêm em 'extendedTextMessage.text'
            texto = (
                mensagem.get("conversation")
                or mensagem.get("extendedTextMessage", {}).get("text")
            )

            if texto:
                return str(texto)

        except (KeyError, IndexError, TypeError, AttributeError):
            return None

        return None

    def get_number(self, payload: dict) -> Optional[str]:
        """Percorre o payload do webhook da Evolution API (v2) e extrai
        apenas os dígitos do número do remetente (sem o sufixo @s.whatsapp.net)."""
        try:
            data = self._get_data_message(payload)
            if not data:
                return None

            key : dict = data.get("key", {})
            # [EVOLUTION API] Em contas com LID recente do WhatsApp, remoteJidAlt traz o número real
            remote_jid : str  = key.get("remoteJidAlt") or key.get("remoteJid", "")

            if "@" in remote_jid:
                numero = remote_jid.split("@")[0] # divide a str por meio de um separador e colocar me uma lista 
                return str(numero) if numero else None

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
            texto_sem_acento = "".join(
                c for c in texto_normalizado if not unicodedata.combining(c)
            )
            return texto_sem_acento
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

    def get_parts_car(self, texto: str, id_modelo_carro: int) -> list[str]:
        try:
            pecas = self._repositorio.get_name_parts(id_modelo_carro=id_modelo_carro)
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

    def get_client(self, placa: str) -> list[dict[str, Any]]:
        try:
            cliente = self._repositorio.get_client_by_license_plate(placa=placa)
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

    def calculate_budget(self, id_modelo_carro: int, pecas_encontradas: list[str]) -> list[dict[str, Any]]:
        dados_pecas = self._repositorio.get_parts_quote(id_modelo_carro=id_modelo_carro, nome_pecas=pecas_encontradas)
        if len(dados_pecas) == 0:
            raise NenhumaPecaEncontrada 
        pecas_valores = []
        for peca in dados_pecas:
            estoque = peca['estoque']
            nome_peca = peca['nome_peca']
            valor = peca['valor']
            desconto = peca['desconto_par']
            quantidade_carro = peca['quantidade_por_carro']
            valor_descontado_peca = ((valor * desconto) / 100)
            valor_desconto = valor - valor_descontado_peca
            valor_final = valor_desconto * (quantidade_carro * 2)
            valor_sem_desconto = valor * quantidade_carro
            estoque_vs_demanda = estoque // quantidade_carro
            pecas_valores.append(
                {
                    'peca': nome_peca,
                    'valor_descontado': valor_final,
                    'valor_nao_descontado': valor_sem_desconto,
                    'desconto': desconto,
                    'unidades_peca' : quantidade_carro,
                    'estoque_vs_demanda': estoque_vs_demanda
                }
            )
        
        return pecas_valores


class WhatsAppSenderService:
    def __init__(self):
        # [EVOLUTION API] Substitui META_API_TOKEN e META_PHONE_ID pelas 3 variáveis da Evolution
        self._api_url = os.getenv("EVOLUTION_API_URL", "").rstrip("/")
        self._api_key = os.getenv("EVOLUTION_API_KEY")
        self._instance = os.getenv("EVOLUTION_INSTANCE")
        
        # [EVOLUTION API] Endpoint padrão v2 para envio de texto simples
        self._base_url = f"{self._api_url}/message/sendText/{self._instance}"

    def _format_terminal_receipt(self, orcamentos: list[dict[str, Any]]) -> str:
        # [EVOLUTION API] Validação atualizada para as variáveis da Evolution API
        if not self._api_url or not self._api_key or not self._instance:
            raise RuntimeError(
                "EVOLUTION_API_URL, EVOLUTION_API_KEY e EVOLUTION_INSTANCE precisam estar configurados"
            )

        linhas = ["```", "=== ORÇAMENTO AUTO PEÇAS ==="]
        total_geral = float()
        total_geral_d += float()
        for item in orcamentos:
            peca: str = item['peca']
            peca = peca.upper()
            quantidade = item['unidades_peca']
            valor = item['valor_descontado']
            valor_s = item['valor_nao_descontado']
            total_geral += float(valor)
            total_geral_d += float(valor_s)
            
            linhas.append(f"- {peca}")
            linhas.append("----------------------------")
            linhas.append("- Descontos são aplicado na compra de peças para mais de um carro -")
            linhas.append("----------------------------")
            linhas.append(f"-  Valor para {quantidade} peça(s) (c/ desc): R$ {valor:.2f}-")
            linhas.append(f"- Valor para {quantidade} peça(s) (s/ desc): R${valor_s:.2f}-")
            linhas.append(f"  Estoque p/ {item['estoque_vs_demanda']} carros")
            linhas.append("----------------------------")
            
        linhas.append(f"TOTAL POR CARRO (s/desc): R$ {total_geral:.2f}")
        linhas.append(f"TOTAL POR CARRO (c/desc): R$ {total_geral_d:.2f}")
        linhas.append("============================")
        linhas.append("```")
        
        return "\n".join(linhas)

    async def send_budget(self, numero_cliente: str, orcamentos: list[dict[str, Any]]) -> bool:
        """Método assíncrono que orquestra a montagem e o disparo para a Evolution API."""
        texto_formatado = self._format_terminal_receipt(orcamentos)

        # [EVOLUTION API] Autenticação via cabeçalho 'apikey' em vez de 'Authorization: Bearer'
        headers = {
            "apikey": self._api_key,
            "Content-Type": "application/json"
        }

        # [EVOLUTION API] Corpo JSON simplificado exigido pela rota /message/sendText/{instance}
        payload = {
            "number": numero_cliente,
            "text": texto_formatado
        }

        async with httpx.AsyncClient() as client:
            try:
                response = await client.post(
                    self._base_url,
                    json=payload,
                    headers=headers,
                    timeout=10.0
                )
                response.raise_for_status()#verifica se uma requisição HTTP falhou e lança uma exceção (HTTPError) caso o código de status indique um erro
                return True
                
            except httpx.HTTPStatusError as e:
                logger.error("Evolution API recusou o envio (HTTP %s): %s", e.response.status_code, e.response.text)
                return False
            except httpx.RequestError as e:
                logger.error("Falha de rede ao contatar a Evolution API: %s", e)
                return False