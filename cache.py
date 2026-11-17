import os
import json
import logging
import redis.asyncio as redis

logger = logging.getLogger(__name__)

# [REDIS] Lê a URL do Redis configurada nas variáveis de ambiente do Railway
REDIS_URL = os.getenv("REDIS_URL")

# [REDIS] Cria o cliente assíncrono com pool interno de conexões.
# decode_responses=True faz o Redis devolver strings Python prontas em vez de bytes (b'...').
redis_client = redis.from_url(REDIS_URL, decode_responses=True) if REDIS_URL else None


async def is_duplicate_webhook(message_id: str, ttl_seconds: int = 300) -> bool:
    """[REDIS - IDEMPOTÊNCIA] Verifica e registra o ID da mensagem de forma atômica.
    Retorna True se o webhook já foi processado nos últimos 5 minutos."""
    if not redis_client or not message_id:
        return False

    try:
        chave = f"webhook:msg:{message_id}"
        # nx=True (Not Exists): só grava se a chave não existir (evita race condition).
        # ex=ttl_seconds: apaga a chave automaticamente após 300s para não encher a RAM.
        inserido = await redis_client.set(chave, "1", ex=ttl_seconds, nx=True)
        return inserido is None
    except Exception as e:
        # Política Fail-Open: se o Redis oscilar, o bot não para de atender clientes
        logger.warning("Falha ao consultar Redis para idempotência (seguindo fluxo): %s", e)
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
    """[REDIS - CACHE] Salva a lista de peças do carro no Redis por 1 hora (3600s)."""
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