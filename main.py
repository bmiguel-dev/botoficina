from fastapi import FastAPI
from contextlib import asynccontextmanager
from database.database import db  
from routes.rotas import router as router_bot
import logging

logging.basicConfig(level=logging.INFO)

@asynccontextmanager
async def lifespan(app: FastAPI):
    db.initiate_tables()
    yield
    
app = FastAPI(lifespan=lifespan)

app.include_router(router=router_bot)

@app.get("/", tags = ['Health'])
def home ():
    return {"status_code": "Está rodando!"}
