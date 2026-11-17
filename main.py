import logging
from contextlib import asynccontextmanager
import httpx
from fastapi import FastAPI

from database.database import db
from oficinabot.cache import close_redis
from routes.rotas import router as router_bot

logging.basicConfig(level=logging.INFO)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # === INICIALIZAÇÃO (STARTUP) ===
    # 1. [POOL] Abre o pool de conexões assíncronas com o PostgreSQL
    await db.connect()
    # 3. [HTTPX] Cria uma única sessão HTTP compartilhada para falar com a Evolution API
    # (mantém conexões TCP/TLS abertas em keep-alive, reduzindo latência e CPU)
    app.state.http_client = httpx.AsyncClient(timeout=10.0)

    yield  # A partir daqui o servidor começa a aceitar requisições HTTP

    # === ENCERRAMENTO (SHUTDOWN) ===
    # Fecha todos os pools de forma limpa quando o Railway reiniciar ou atualizar o container
    await app.state.http_client.aclose()
    await close_redis()
    await db.disconnect()


app = FastAPI(lifespan=lifespan)

app.include_router(router=router_bot)


@app.get("/", tags=['Health'])
def home():
    return {"status_code": "ok"}