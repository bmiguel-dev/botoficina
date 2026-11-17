import asyncio
import logging
from database.database import db

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


async def main():
    logger.info("Iniciando verificação de tabelas e seed...")
    await db.connect()
    try:
        await db.initiate_tables()
        logger.info("Banco de dados pronto!")
    finally:
        await db.disconnect()


if __name__ == "__main__":
    asyncio.run(main())