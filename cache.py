import os
import json
import logging
import redis.asyncio as redis

logger = logging.getLogger(__name__)

REDIS_URL = os.getenv("REDIS_URL")
redis_client = redis.from_url(REDIS_URL, decode_responses=True) if REDIS_URL else None


async def is_duplicate_webhook(message_id: str, ttl_seconds: int = 300) -> bool:
    """[REDIS - IDEMPOTÊNCIA] Verifica e registra o ID da mensagem de forma atômica."""
    if not redis_client or not message_id:
        return False

    try:
        chave = f"webhook:msg:{message_id}"
        inserido = await redis_client.set(chave, "1", ex=ttl_seconds, nx=True)
        return inserido is None
    except Exception as e:
        logger.warning("Falha ao consultar Redis para idempotência (seguindo fluxo): %s", e)
        return False


async def mark_bot_sent_message(message_id: str, ttl_seconds: int = 60) -> None:
    """[REDIS - ANTI-LOOP] Registra o ID da mensagem enviada pelo bot antes mesmo
    do webhook de confirmação voltar da Evolution API."""
    if not redis_client or not message_id:
        return

    try:
        await redis_client.set(f"bot:sent:{message_id}", "1", ex=ttl_seconds)
    except Exception as e:
        logger.warning("Falha ao registrar ID enviado pelo bot no Redis: %s", e)


async def is_bot_sent_message(message_id: str) -> bool:
    """[REDIS - ANTI-LOOP] Retorna True se a mensagem foi disparada pelo próprio FastAPI."""
    if not redis_client or not message_id:
        return False

    try:
        return bool(await redis_client.exists(f"bot:sent:{message_id}"))
    except Exception as e:
        logger.warning("Falha ao verificar anti-loop no Redis: %s", e)
        return False


async def get_cached_parts_car(id_modelo_carro: int) -> list[str] | None:
    """[REDIS - CACHE] Busca a lista de nomes de peças do carro na memória RAM."""
    if not redis_client:
        return None

    try:
        dados = await redis_client.get(f"catalogo:pecas:{id_modelo_carro}")
        return json.loads(dados) if dados else None
    except Exception as e:
        logger.warning("Falha ao ler cache de peças no Redis: %s", e)
        return None


async def set_cached_parts(id_modelo_carro: int, pecas: list[str], ttl_seconds: int = 10800) -> None:
    """[REDIS - CACHE] Salva a lista de peças do carro no Redis."""
    if not redis_client:
        return

    try:
        await redis_client.set(
            f"catalogo:pecas:{id_modelo_carro}",
            json.dumps(pecas),
            ex=ttl_seconds
        )
    except Exception as e:
        logger.warning("Falha ao gravar cache de peças no Redis: %s", e)


async def close_redis() -> None:
    """[REDIS] Fecha as conexões com o Redis no encerramento da aplicação."""
    if redis_client:
        await redis_client.aclose()

# === CONTROLE DE SESSÃO DO MODO ADMIN ===

async def get_admin_state(numero_admin: str) -> str | None:
    """Retorna a etapa atual do menu ADM no Redis ou None se estiver fora do modo ADM."""
    if not redis_client or not numero_admin:
        return None

    try:
        return await redis_client.get(f"admin:state:{numero_admin}")
    except Exception as e:
        logger.warning("Falha ao ler estado admin no Redis: %s", e)
        return None


async def set_admin_state(numero_admin: str, state: str, ttl_seconds: int = 600) -> None:
    """Define/renova a etapa atual do menu ADM (expira em 10 min de inatividade)."""
    if not redis_client or not numero_admin:
        return

    try:
        await redis_client.set(f"admin:state:{numero_admin}", state, ex=ttl_seconds)
    except Exception as e:
        logger.warning("Falha ao salvar estado admin no Redis: %s", e)


async def clear_admin_state(numero_admin: str) -> None:
    """Encerra a sessão ADM imediatamente (corta o modo ADM)."""
    if not redis_client or not numero_admin:
        return

    try:
        await redis_client.delete(f"admin:state:{numero_admin}")
    except Exception as e:
        logger.warning("Falha ao remover estado admin no Redis: %s", e)


# === CACHE DE CATÁLOGO DE PEÇAS ===

async def get_cached_parts_car(id_modelo_carro: int) -> list[str] | None:
    if not redis_client:
        return None

    try:
        dados = await redis_client.get(f"catalogo:pecas:{id_modelo_carro}")
        return json.loads(dados) if dados else None
    except Exception as e:
        logger.warning("Falha ao ler cache de peças no Redis: %s", e)
        return None


async def set_cached_parts(id_modelo_carro: int, pecas: list[str], ttl_seconds: int = 10800) -> None:
    if not redis_client:
        return

    try:
        await redis_client.set(
            f"catalogo:pecas:{id_modelo_carro}",
            json.dumps(pecas),
            ex=ttl_seconds
        )
    except Exception as e:
        logger.warning("Falha ao gravar cache de peças no Redis: %s", e)


async def invalidate_cached_parts(id_modelo_carro: int) -> None:
    """Remove o cache do catálogo de um carro após cadastrar nova peça."""
    if not redis_client:
        return

    try:
        await redis_client.delete(f"catalogo:pecas:{id_modelo_carro}")
    except Exception as e:
        logger.warning("Falha ao invalidar cache de peças no Redis: %s", e)


