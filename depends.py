import json
from fastapi import Request, Depends, HTTPException
from psycopg import AsyncConnection

from database.database import db
from service.servicesbot import (
    WhatsAppParserService,
    MessageAnalyzerService,
    QuoteCalculationService,
    WhatsAppSenderService,
)
from service.admin_service import AdminService
from service.orchestrator import BotOrchestrator
from repositorio import BotRepository
from cache import is_duplicate_webhook, is_bot_sent_message


async def validar_idempotencia(request: Request):
    """[REDIS] Intercepta webhooks duplicados ou ecos do próprio bot antes mesmo
    do FastAPI pegar uma conexão do pool do PostgreSQL."""
    try:
        body: dict = await request.json()
    except json.JSONDecodeError:
        return

    evento = str(body.get("event") or "").lower()
    if evento == "messages.upsert":
        message_id = ((body.get("data") or {}).get("key") or {}).get("id")
        if not message_id:
            return

        # 1. Trava anti-loop: foi o próprio bot que enviou essa mensagem?
        if await is_bot_sent_message(message_id):
            raise HTTPException(status_code=200, detail="Eco do próprio bot ignorado")

        # 2. Trava de idempotência: a Evolution API reenviou o mesmo webhook?
        if await is_duplicate_webhook(message_id):
            raise HTTPException(status_code=200, detail="Evento duplicado ignorado")

def get_service_message_analyzer_service(
    conn: AsyncConnection = Depends(db.get_connection),
) -> MessageAnalyzerService:
    repositorio_conn = BotRepository(db_connection=conn)
    return MessageAnalyzerService(repositorio_conn)


def get_service_quote_calculation_service(
    conn: AsyncConnection = Depends(db.get_connection),
) -> QuoteCalculationService:
    repositorio_conn = BotRepository(db_connection=conn)
    return QuoteCalculationService(repositorio_conn)


def get_whatsapp_sender_service(request: Request) -> WhatsAppSenderService:
    """[HTTPX] Injeta o cliente HTTP global armazenado em app.state no WhatsAppSenderService."""
    http_client = getattr(request.app.state, "http_client", None)
    return WhatsAppSenderService(http_client=http_client)


def get_admin_service(
    conn: AsyncConnection = Depends(db.get_connection),
    sender: WhatsAppSenderService = Depends(get_whatsapp_sender_service),
) -> AdminService:
    repositorio_conn = BotRepository(db_connection=conn)
    return AdminService(repositorio=repositorio_conn, sender=sender)


def get_bot_orchestrator(
    parser: WhatsAppParserService = Depends(WhatsAppParserService),
    analyzer: MessageAnalyzerService = Depends(get_service_message_analyzer_service),
    calculator: QuoteCalculationService = Depends(get_service_quote_calculation_service),
    sender: WhatsAppSenderService = Depends(get_whatsapp_sender_service),
    admin_service: AdminService = Depends(get_admin_service),
) -> BotOrchestrator:
    """Agrega todos os serviços da aplicação em uma única dependência para as rotas."""
    return BotOrchestrator(
        parser=parser,
        analyzer=analyzer,
        calculator=calculator,
        sender=sender,
        admin_service=admin_service,
    )