import os
from dotenv import load_dotenv
# [ASYNC / POOL] Importa o pool assíncrono do psycopg v3 e o dict_row
# O dict_row substitui o antigo RealDictConnection do psycopg2, fazendo
# com que fetchone() e fetchall() retornem dicionários (ex: row['id']).
from psycopg_pool import AsyncConnectionPool
from psycopg.rows import dict_row

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL")


class Database:
    def __init__(self, link: str = DATABASE_URL):
        self._db_link = link
        # [POOL] Cria o pool de conexões reutilizáveis:
        # - min_size=2: mantém 2 conexões sempre aquecidas e prontas.
        # - max_size=10: limita o máximo de conexões simultâneas para não estourar a RAM do Postgres no Railway.
        # - open=False: impede que o pool tente conectar antes do event loop do FastAPI iniciar.
        # - kwargs={"row_factory": dict_row}: garante retorno em formato dict em todas as queries.
        self._pool = AsyncConnectionPool(
            conninfo=self._db_link,
            min_size=2,
            max_size=10,
            open=False,
            kwargs={"row_factory": dict_row}
        )

    async def connect(self):
        """[POOL] Abre o pool de conexões. Deve ser chamado no lifespan do main.py."""
        await self._pool.open()

    async def disconnect(self):
        """[POOL] Fecha todas as conexões abertas ao desligar o servidor."""
        await self._pool.close()

    async def get_connection(self):
        """[ASYNC] Dependência do FastAPI que empresta uma conexão do pool
        e a devolve automaticamente ao final da requisição (sem fechar o socket)."""
        async with self._pool.connection() as conn:
            yield conn

    async def initiate_tables(self):
        """[ASYNC] Cria tabelas e índices usando uma conexão emprestada do pool."""
        queries_criacao = [
            """
            CREATE TABLE IF NOT EXISTS modelos_carro (
                id SERIAL PRIMARY KEY,
                nome_modelo VARCHAR(100) NOT NULL,
                ano_carro INT NOT NULL,
                UNIQUE (nome_modelo, ano_carro)
            );
            """,
            """
            CREATE TABLE IF NOT EXISTS clientes (
                id SERIAL PRIMARY KEY,
                placa VARCHAR(10) UNIQUE NOT NULL,
                nome VARCHAR(100) NOT NULL,
                id_modelo_carro_c INT REFERENCES modelos_carro(id),
                numero_contato VARCHAR(20),
                cpf_cnpj VARCHAR(18) NOT NULL
            );
            """,
            """
            CREATE TABLE IF NOT EXISTS pecas (
                id SERIAL PRIMARY KEY,
                nome_peca VARCHAR(100) NOT NULL,
                id_modelo_carro_p INT REFERENCES modelos_carro(id) NOT NULL,
                valor DECIMAL(10, 2) NOT NULL,
                quantidade_por_carro INT NOT NULL,
                estoque INT DEFAULT 10,
                desconto_par DECIMAL(10, 2) DEFAULT 0.00,
                UNIQUE (nome_peca, id_modelo_carro_p) 
            );
            """,
            "CREATE INDEX IF NOT EXISTS idx_clientes_placa ON clientes(placa);",
            "CREATE INDEX IF NOT EXISTS idx_pecas_modelo ON pecas(id_modelo_carro_p, nome_peca);"
            "CREATE INDEX IF NOT EXISTS idx_pecas_estoque_baixo ON pecas(estoque) WHERE estoque < 10;"
        ]

        # [ASYNC] Empresta conexão do pool e executa cada comando com 'await'
        async with self._pool.connection() as conn:
            async with conn.cursor() as cursor:
                for query in queries_criacao:
                    await cursor.execute(query)
            await conn.commit()

        await self._seed_banco()

    async def _seed_banco(self):
        """[ASYNC] Insere os modelos de carros, peças e clientes iniciais de forma idempotente."""
        modelos_iniciais = [
            ("CHEVROLET ONIX 1.0", 2019),
            ("TOYOTA COROLLA XEI 2.0", 2015),
            ("JEEP COMPASS LONGITUDE 2.0 DIESEL", 2021),
            ("FIAT STRADA FREEDOM 1.3", 2022),
            ("VOLKSWAGEN GOL 1.6 G6", 2014)
        ]

        pecas_iniciais = [
            # CHEVROLET ONIX 1.0 (2019) - ID 1
            ("PASTILHA DE FREIO DIANTEIRA", 1, 142.00, 1, 5.00),
            ("FILTRO DE OLEO", 1, 35.00, 1, 0.00),
            ("AMORTECEDOR DIANTEIRO", 1, 340.00, 2, 8.00),
            ("DISCO DE FREIO DIANTEIRO", 1, 160.00, 2, 10.00),
            # TOYOTA COROLLA XEI 2.0 (2015) - ID 2
            ("PASTILHA DE FREIO DIANTEIRA", 2, 180.00, 1, 1.50),
            ("FILTRO DE OLEO", 2, 45.00, 1, 0.00),
            ("AMORTECEDOR DIANTEIRO", 2, 798.00, 2, 7.00),
            ("DISCO DE FREIO DIANTEIRO", 2, 280.00, 2, 10.00),
            # JEEP COMPASS LONGITUDE 2.0 DIESEL (2021) - ID 3
            ("PASTILHA DE FREIO DIANTEIRA", 3, 240.00, 1, 6.00),
            ("FILTRO DE OLEO DIESEL", 3, 55.00, 1, 1.00),
            ("AMORTECEDOR DIANTEIRO", 3, 650.00, 2, 8.00),
            ("DISCO DE FREIO DIANTEIRO", 3, 320.00, 2, 12.00),
            # FIAT STRADA FREEDOM 1.3 (2022) - ID 4
            ("PASTILHA DE FREIO DIANTEIRA", 4, 130.00, 1, 5.00),
            ("FILTRO DE OLEO", 4, 38.00, 1, 8.00),
            ("AMORTECEDOR DIANTEIRO", 4, 390.00, 2, 5.00),
            ("KIT DE EMBREAGEM", 4, 1108.00, 1, 8.00),
            # VOLKSWAGEN GOL 1.6 G6 (2014) - ID 5
            ("PASTILHA DE FREIO DIANTEIRA", 5, 95.00, 1, 5.00),
            ("FILTRO DE OLEO", 5, 30.00, 1, 7.00),
            ("AMORTECEDOR DIANTEIRO", 5, 290.00, 2, 8.00),
            ("DISCO DE FREIO DIANTEIRO", 5, 140.00, 2, 5.00)
        ]

        clientes_iniciais = [
            ("ABC1234", "João Silva", 1, "5527998987355", "12345678901"),
            ("XYZ9876", "Maria Souza", 2, "5527998987355", "10987654321"),
            ("QWE5F678", "Empresa Logística", 4, "5527998987355", "12345678000199")
        ]

        query_insert_modelos = """
            INSERT INTO modelos_carro (nome_modelo, ano_carro)
            VALUES (%s, %s)
            ON CONFLICT (nome_modelo, ano_carro) DO NOTHING;
        """

        query_insert_pecas = """
            INSERT INTO pecas (nome_peca, id_modelo_carro_p, valor, quantidade_por_carro, desconto_par)
            VALUES (%s, %s, %s, %s, %s)
            ON CONFLICT (nome_peca, id_modelo_carro_p) DO NOTHING;
        """

        query_insert_clientes = """
            INSERT INTO clientes (placa, nome, id_modelo_carro_c, numero_contato, cpf_cnpj)
            VALUES (%s, %s, %s, %s, %s)
            ON CONFLICT (placa) DO NOTHING;
        """

        async with self._pool.connection() as conn:
            async with conn.cursor() as cursor:
                # [ASYNC] executemany envia os lotes de uma vez, muito mais rápido que um loop de execute()
                await cursor.executemany(query_insert_modelos, modelos_iniciais)
                await cursor.executemany(query_insert_pecas, pecas_iniciais)
                await cursor.executemany(query_insert_clientes, clientes_iniciais)
            await conn.commit()


# Instância global
db = Database()