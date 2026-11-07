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
    def get_message (self, payload : dict) -> str:
        try:
            entry = payload["entry"][0]
            changes = entry["changes"][0]
            value = changes["value"]
            
            if "messages" in value:
                mensagem = value["messages"][0]
                
                if mensagem["type"] == "text":
                    return mensagem["text"]["body"]
                    
        # Capturamos KeyError (chave não existe) e IndexError (lista vazia no [0])
        except (KeyError, IndexError, TypeError):
            return None
            
        # Caso seja outro tipo de mensagem (ex: imagem), chega aqui e retorna None
        return None

    def get_number ( self, payload : dict) -> str:
        """Percorre o payload do webhook do WhatsApp (Meta API) e extrai 
        o número do remetente (quem enviou a mensagem).
        
        Retorna o número em formato de string ou None se não for uma mensagem válida"""
        try:
            # Navega com segurança pela estrutura aninhada da Meta
            entry = payload["entry"][0]
            changes = entry["changes"][0]
            value = changes["value"]
            # Verifica se o payload contém de facto "messages" 
            # (ignora webhooks de status como 'sent', 'delivered', 'read')
            if "messages" in value and len(value["messages"]) > 0:
                numero = value["messages"][0]["from"]
                
                if numero:
                    return str(numero)
                    
        except (KeyError, IndexError, AttributeError, TypeError) as e:
            # Em caso de qualquer anomalia estrutural inesperada, evitamos que a API "quebre"
            # Opcional: podes adicionar um logger aqui -> logger.warning(f"Payload inválido: {e}")
            return None
            
        return None
                    

class MessageAnalyzerService: 
    def __init__(self, repositorio : BotRepository): # Supondo BotRepository importado
        self._repositorio = repositorio

    def _get_normal_text(self, texto: str) -> str:
        # Prevenção caso o input venha vazio ou nulo da API do WhatsApp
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
            #ABC1234
        padrao_placa = r'[A-Z]{3}-?[0-9][A-Z0-9][0-9]{2}'
        try:
            match = re.search(padrao_placa, texto_normalizado)
            return match.group(0) if match else None
        except Exception:
            return None
    
    # --- Configuração do reconhecimento de peças ---------------------------
    # Palavras que aparecem nos nomes das peças mas não identificam nada ("DE" etc.)
    PALAVRAS_IGNORADAS = {"DE", "DO", "DA", "DOS", "DAS", "E", "O", "A", "OS", "AS", "UM", "UMA", "PARA", "PRA", "COM"}
    # Quão parecidas duas PALAVRAS precisam ser (0-100) para contarem como a mesma
    SIMILARIDADE_PALAVRA = 85
    # Pontos mínimos para uma peça entrar no orçamento (ver explicação em get_parts_car)
    PONTOS_MINIMOS_PECA = 0.9

    def _palavras_uteis(self, texto: str) -> list[str]:
        """Normaliza (maiúsculo, sem acento), separa em palavras sem pontuação
        e descarta palavras sem significado ("DE", "O", etc.)."""
        texto_normalizado = self._get_normal_text(texto=texto)
        palavras = re.findall(r"[A-Z0-9]+", texto_normalizado)
        return [p for p in palavras if len(p) >= 2 and p not in self.PALAVRAS_IGNORADAS]

    def _palavras_parecidas(self, a: str, b: str) -> bool:
        """Compara DUAS PALAVRAS inteiras (fuzz.ratio). 'DIA' x 'DIANTEIRO' = 50, não casa;
        'AMORTECEDO' x 'AMORTECEDOR' = 95, casa."""
        return a == b or fuzz.ratio(a, b) >= self.SIMILARIDADE_PALAVRA

    def get_parts_car(self, texto: str, id_modelo_carro: int) -> list[str]:
        try:
            pecas = self._repositorio.get_name_parts(id_modelo_carro=id_modelo_carro)
        except Exception as e:
            raise RepositorioFalhouError(f"Erro ao buscar catálogo de peças: {str(e)}")

        palavras_mensagem = set(self._palavras_uteis(texto))
        if not palavras_mensagem or not pecas:
            return []

        # {"DISCO DE FREIO DIANTEIRO": ["DISCO", "FREIO", "DIANTEIRO"], ...}
        # O catálogo também é normalizado (sem acento): "ÓLEO" vira "OLEO".
        palavras_por_peca = {peca: self._palavras_uteis(peca) for peca in pecas}

        pecas_encontradas = []
        for peca, palavras_peca in palavras_por_peca.items():
            pontos = 0.0
            for palavra_peca in palavras_peca:
                # O cliente escreveu algo parecido com esta palavra da peça?
                if not any(self._palavras_parecidas(palavra_peca, pm) for pm in palavras_mensagem):
                    continue
                # Quanto mais peças do catálogo têm essa palavra, menos ela vale:
                # "AMORTECEDOR" só existe em 1 peça (vale 1 ponto); "FREIO" existe em
                # 2 (vale 0,5); "DIANTEIRO" existe em 3 (vale 0,33).
                pecas_com_a_palavra = sum(
                    1
                    for outras in palavras_por_peca.values()
                    if any(self._palavras_parecidas(palavra_peca, o) for o in outras)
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
    def __init__(self, repositorio : BotRepository):
        self._repositorio = repositorio

    #desconto é dado quando é peça pra mais de um carro
    def calculate_budget(self,id_modelo_carro : int, pecas_encontradas : list[str]) -> list[dict[str,Any]]:
        dados_pecas = self._repositorio.get_parts_quote(id_modelo_carro=id_modelo_carro, nome_pecas =pecas_encontradas)# [{{}}]
        if len(dados_pecas) == 0:
            raise NenhumaPecaEncontrada 
        pecas_valores = []
        for peca in dados_pecas:
            estoque = peca['estoque']
            nome_peca = peca['nome_peca']
            valor = peca['valor']
            desconto = peca['desconto_par']
            quantidade_carro = peca['quantidade_por_carro']
            valor_descontado_peca = ((valor * desconto)/100)
            valor_desconto = valor - valor_descontado_peca
            valor_final = valor_desconto * (quantidade_carro * 2 )
            estoque_vs_demanda = estoque // quantidade_carro
            pecas_valores.append(
                {'peca':nome_peca, 'valor_descontado' : valor_final,"valor_nao_descontado": valor, 
                'desconto' : desconto,'estoque_vs_demanda' : estoque_vs_demanda}
                )
        
        return pecas_valores

    

class WhatsAppSenderService:
    def __init__(self):
        # Em produção, estas credenciais vêm de variáveis de ambiente (.env)
        # Nunca escreva o token diretamente no código por questões de segurança.
        self._token = os.getenv("META_API_TOKEN")
        self._phone_id = os.getenv("META_PHONE_ID")
        
        # A URL base da Graph API da Meta (versão 17.0 ou superior)
        self._base_url = f"https://graph.facebook.com/v17.0/{self._phone_id}/messages"

    def _formatar_recibo_terminal(self, orcamentos: list[dict[str, Any]]) -> str:

        if not self._token or not self._phone_id:
            raise RuntimeError("META_API_TOKEN e META_PHONE_ID precisam estar configurados")
        """
        Recebe a lista mastigada pelo QuoteCalculationService e monta a string visual.
        Os três acentos graves (```) forçam o WhatsApp a usar fonte monoespaçada,
        simulando a tela de um terminal ou um cupom fiscal alinhado.
        """
        linhas = ["```", "=== ORÇAMENTO AUTO PEÇAS ==="]
        
        total_geral = float()
        
        for item in orcamentos:
            # Extrai os dados do dicionário montado no passo anterior
            peca : str = item['peca']
            peca = peca.upper()
            valor = item['valor_descontado']
            valor_s = item['valor_nao_descontado']
            total_geral += float(valor)
            
            # Formata cada linha com espaçamento fixo para manter o alinhamento
            linhas.append(f"- {peca}")
            linhas.append("----------------------------")
            linhas.append("- Descontos são aplicado na compra de peças para mais de um carro -")
            linhas.append("----------------------------")
            linhas.append(f"  Valor (c/ desc): R$ {valor:.2f}")
            linhas.append(f"- Valor (s/ desc): R${valor_s:.2f}")
            linhas.append(f"  Estoque p/ {item['estoque_vs_demanda']} carros")
            linhas.append("----------------------------")
            
            
        linhas.append(f"TOTAL: R$ {total_geral:.2f}")
        linhas.append("============================")
        linhas.append("```") # Fecha a formatação monoespaçada
        
        # Junta todas as linhas em um único texto, separadas por quebra de linha (\n)
        return "\n".join(linhas)

    async def enviar_orcamento(self, numero_cliente: str, orcamentos: list[dict[str, Any]]) -> bool:
        """
        Método assíncrono (async) que orquestra a montagem e o disparo para a Meta.
        """
        # 1. Prepara o texto final
        texto_formatado = self._formatar_recibo_terminal(orcamentos)

        # 2. Monta o passaporte (Headers)
        # O cabeçalho Authorization com 'Bearer' é a forma padrão do mercado
        # para enviar tokens de segurança em requisições HTTP.
        headers = {
            "Authorization": f"Bearer {self._token}",
            "Content-Type": "application/json"
        }

        # 3. Monta o pacote de dados (Payload JSON)
        # A Meta exige exatamente esta anatomia de chaves para aceitar a mensagem.
        payload = {
            "messaging_product": "whatsapp",
            "to": numero_cliente, # O número de destino (ex: 5511999999999)
            "type": "text",
            "text": {
                "body": texto_formatado
            }
        }

        # 4. Dispara a requisição de forma assíncrona
        # O bloco 'async with' garante que a conexão de rede seja fechada adequadamente 
        # mesmo se ocorrer um erro durante o envio.
        async with httpx.AsyncClient() as client:
            try:
                # O 'await' libera a CPU do servidor para atender outros clientes 
                # enquanto a mensagem viaja até os servidores do Mark Zuckerberg.
                response = await client.post(
                    self._base_url,
                    json=payload,
                    headers=headers,
                    timeout=10.0 # Proteção: desiste se a Meta demorar mais de 10s
                )
                
                # O método raise_for_status() aciona um erro automaticamente se a 
                # Meta devolver códigos de falha (como 400 Bad Request ou 401 Unauthorized)
                response.raise_for_status()
                
                return True # Sucesso absoluto no envio
                
            except httpx.HTTPStatusError as e:
                # Captura erros onde a requisição chegou, mas a Meta recusou o formato ou token
                logger.error("Meta recusou o envio (HTTP %s): %s", e.response.status_code, e.response.text)
                return False
            except httpx.RequestError as e:
                # Captura erros de infraestrutura (falta de internet no Render, DNS caindo)
                logger.error("Falha de rede ao contatar a Meta: %s", e)
                return False