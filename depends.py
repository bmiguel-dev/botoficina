import json
from fastapi import Request, Depends, HTTPException
# [ASYNC] Substitui a conexão síncrona do psycopg2 pelo AsyncConnection do psycopg v3
from psycopg import AsyncConnection

from database.database import db
from service.servicesbot import MessageAnalyzerService, QuoteCalculationService, WhatsAppSenderService
from repositorio import BotRepository
from oficinabot.cache import is_duplicate_webhook


async def validar_idempotencia(request: Request):
    """[REDIS - IDEMPOTÊNCIA] Intercepta webhooks duplicados antes mesmo do FastAPI
    pegar uma conexão do pool do PostgreSQL."""
    try:
        body: dict = await request.json()
    except json.JSONDecodeError:
        return

    evento = str(body.get("event") or "").lower()
    if evento == "messages.upsert":
        message_id = ((body.get("data") or {}).get("key") or {}).get("id")
        if message_id and await is_duplicate_webhook(message_id):
            # Retorna HTTP 200 imediato para a Evolution API não tentar reenviar
            raise HTTPException(status_code=200, detail="Evento duplicado ignorado")


def get_service_message_analyzer_service(
    conn: AsyncConnection = Depends(db.get_connection)
) -> MessageAnalyzerService:
    repositorio_conn = BotRepository(db_connection=conn)
    return MessageAnalyzerService(repositorio_conn)


def get_service_quote_calculation_service(
    conn: AsyncConnection = Depends(db.get_connection)
) -> QuoteCalculationService:
    repositorio_conn = BotRepository(db_connection=conn)
    return QuoteCalculationService(repositorio_conn)


def get_whatsapp_sender_service(request: Request) -> WhatsAppSenderService:
    """[HTTPX] Injeta o cliente HTTP global armazenado em app.state no WhatsAppSenderService."""
    http_client = getattr(request.app.state, "http_client", None)
    return WhatsAppSenderService(http_client=http_client)