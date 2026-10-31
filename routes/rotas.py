import os
from fastapi import APIRouter, Request, HTTPException, Query, Depends
from fastapi.responses import PlainTextResponse

# Na prática, você importará os serviços que construímos aqui
# from services import MessageAnalyzerService, QuoteCalculationService, WhatsAppSenderService

router = APIRouter()

# Variável de ambiente configurada no Render com a senha que você cadastrou no painel da Meta
VERIFY_TOKEN = os.getenv("META_VERIFY_TOKEN", "meu_token_super_secreto")

@router.get("/webhook")
async def verificar_webhook(
    mode: str = Query(None, alias="hub.mode"),
    token: str = Query(None, alias="hub.verify_token"),
    challenge: str = Query(None, alias="hub.challenge")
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
        return PlainTextResponse(content=challenge)
    
    # Se um invasor tentar bater nessa rota, bloqueamos com erro 403 (Proibido)
    raise HTTPException(status_code=403, detail="Token de verificação inválido")


@router.post("/webhook")
async def receber_mensagem(
    request: Request,
    # O Depends() do FastAPI instancia e injeta as suas classes automaticamente
    # analyzer: MessageAnalyzerService = Depends(),
    # calculator: QuoteCalculationService = Depends(),
    # sender: WhatsAppSenderService = Depends()
):
    """
    ROTA 2: O Orquestrador da Conversa.
    O webhook da Meta envia um POST para cá a cada interação do cliente.
    """
    # 1. Captura o pacote JSON inteiro enviado pelos servidores da Meta
    body = await request.json()

    try:
        # A anatomia do JSON da Meta é profunda e aninhada.
        # Precisamos mergulhar nessas chaves para encontrar quem enviou e o que foi dito.
        mensagem_dados = body["entry"][0]["changes"][0]["value"]["messages"][0]
        numero_cliente = body["entry"][0]["changes"][0]["value"]["contacts"][0]["wa_id"]
        
        # Filtro de segurança: se o cliente mandar áudio ou foto, o bot ignora
        if mensagem_dados["type"] != "text":
            return {"status": "ok"}
            
        texto_cliente = mensagem_dados["text"]["body"]
        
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