from database.database import db
from fastapi import Depends
from service.servicesbot import MessageAnalyzerService, QuoteCalculationService
from repositorio import BotRepository
from psycopg2.extensions import connection

def get_service_message_analyzer_service (conn : connection = Depends(db.get_connection)) -> MessageAnalyzerService:
    repositorio_conn = BotRepository(db_connection=conn)
    return MessageAnalyzerService(repositorio_conn)

def get_service_quote_calculation_service(conn : connection = Depends(db.get_connection)) -> QuoteCalculationService:
    repositorio_conn = BotRepository(db_connection=conn)
    return QuoteCalculationService(repositorio_conn)