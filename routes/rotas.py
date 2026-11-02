import os
from fastapi import APIRouter, Request, HTTPException, Query, Depends
from fastapi.responses import PlainTextResponse
from service.servicesbot import * 
from depends import *

# Na prática, você importará os serviços que construímos aqui
# from services import MessageAnalyzerService, QuoteCalculationService, WhatsAppSenderService
router = APIRouter(prefix="/webhook",tags=['Bot_Mensagens'])

# Variável de ambiente configurada no Render com a senha que você cadastrou no painel da Meta
VERIFY_TOKEN = os.getenv("META_VERIFY_TOKEN")

@router.get("")
async def verificar_webhook(
    mode: str = Query(None, alias="hub.mode"), # avisa que esta conectando a api meta ao servidor
    token: str = Query(None, alias="hub.verify_token"), # senha que vai cadastrar no painel meta e chega nessa variavel
    challenge: str = Query(None, alias="hub.challenge") # numero aleatorio gerado pela meta e o servidor tem que devolver o mesmo numero
): 
    """
    ROTA 1: Validação de Segurança da Meta.
    Quando você cadastra a URL do seu bot no painel de desenvolvedor, 
    a Meta faz um GET imediato para garantir que o servidor é seu.
    """
    # Verifica se a Meta quer se inscrever (subscribe) e se a senha está correta
    if mode == "subscribe" and token == VERIFY_TOKEN:
        # A Meta exige que você devolva APENAS o número do 'challenge' em texto puro.
        # Retornar um JSON aqui faria a validação falhar.
        return PlainTextResponse(content=challenge) # O PlainTextResponse força devolver um texto puro por isso ele é necessário nesse caso que a meta exige um texto puro
    
    # Se um invasor tentar bater nessa rota, bloqueamos com erro 403 (Proibido)
    raise HTTPException(status_code=403, detail="Token de verificação inválido")


@router.post("")
async def receber_mensagem(
    request: Request,
    extrair_mensagem : WhatsAppParserService = Depends(WhatsAppParserService),
    analisar_mensagem : MessageAnalyzerService = Depends(get_service_message_analyzer_service),
    calculos_mensagem : QuoteCalculationService = Depends(get_service_quote_calculation_service),
    entregar_mensagem : WhatsAppSenderService = Depends(WhatsAppSenderService)
):
    """
    ROTA 2: O Orquestrador da Conversa.
    O webhook da Meta envia um POST para cá a cada interação do cliente.
    """
    # 1. Captura o pacote JSON inteiro enviado pelos servidores da Meta
    body = await request.json()

    try:
        # A anatomia do JSON da Meta é profunda e aninhada.
        mensagem_texto =  extrair_mensagem.get_message(body)
        capturar_numero = extrair_mensagem.get_number(body)
        placa_carro = analisar_mensagem.get_licence_plate(mensagem_texto)
        pecas_carro = analisar_mensagem.get_parts_car(mensagem_texto)
        dados_cliente = analisar_mensagem.get_client(placa=placa_carro)
        modelo_carro = dados_cliente['id_modelo_carro_c']
        calculos_orcamento = calculos_mensagem.calculate_budget(id_modelo_carro=modelo_carro, pecas_encontradas=pecas_carro)
        entregar_mensagem.enviar_orcamento(numero_cliente=capturar_numero, orcamentos = calculos_orcamento)
        # === INÍCIO DA ORQUESTRAÇÃO DOS SEUS SERVIÇOS ===
        
        # PASSO A: O Analisador extrai os dados crus
        # placa_extraida = analyzer.get_licence_plate(texto_cliente)
        # pecas_extraidas = analyzer.get_parts_car(texto_cliente, id_modelo_carro=1)
        
        # PASSO B: A Calculadora processa a matemática e regras de negócio
        # orcamentos = calculator.calculate_value(id_modelo_carro=1, pecas_encontradas=pecas_extraidas)
        
        # PASSO C: O Sender despacha o resultado de volta para a nuvem da Meta
        # await sender.enviar_orcamento(numero_cliente, orcamentos)
        
        # === FIM DA ORQUESTRAÇÃO ===

    except KeyError:
        # PROTEÇÃO ESTRUTURAL: A Meta manda POSTs para essa mesma rota quando o 
        # cliente recebe a mensagem (status 'delivered') e quando lê (status 'read').
        # Esses POSTs não têm a chave "messages". O KeyError captura isso e o 'pass' 
        # ignora silenciosamente, mantendo o bot rodando.
        pass
    except Exception as e:
        # Joga qualquer erro crítico para o log do Render, mas não trava o servidor
        print(f"Erro interno de processamento: {e}")

    # REGRA DE OURO DA META: Seu servidor DEVE devolver status 200 OK muito rápido.
    # Se você não retornar isso, a Meta acha que seu bot caiu e entra em loop, 
    # reenviando a mesma mensagem do cliente dezenas de vezes.
    return {"status": "ok"}