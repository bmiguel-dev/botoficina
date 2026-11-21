import logging
from fastapi import APIRouter, Request, Depends

from service.orchestrator import BotOrchestrator
from depends import get_bot_orchestrator, validar_idempotencia

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/webhook", tags=["Bot_Mensagens"])


@router.post("", dependencies=[Depends(validar_idempotencia)])
async def get_message(
    request: Request,
    orchestrator: BotOrchestrator = Depends(get_bot_orchestrator),
):
    """
    Endpoint de entrada dos webhooks da Evolution API.
    Sempre devolve HTTP 200 para evitar retentativas desnecessárias.
    """
    body: dict = await request.json()
    logger.info("=== PAYLOAD DA EVOLUTION API ===\n%s", body)

    await orchestrator.process_webhook(body)

    return {"status": "ok"}