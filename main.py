from fastapi import FastAPI
from contextlib import asynccontextmanager
from database.database import db  
from routes.rotas import router as router_bot

@asynccontextmanager
async def lifespan(app: FastAPI):
    db.initiate_tables()
    yield
    
app = FastAPI(lifespan=lifespan)

app.include_router(router=router_bot)

@app.get("/", tags = ['Health'])
def home ():
    return {"status_code": "Está rodando!"}
