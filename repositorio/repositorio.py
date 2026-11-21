from typing import Any, Optional
# [ASYNC] Substitui 'from psycopg2.extensions import connection' pelo tipo assíncrono do psycopg v3
from psycopg import AsyncConnection


class BotRepository:
    def __init__(self, db_connection: AsyncConnection):
        self._conn = db_connection

    async def get_client_by_license_plate(self, placa: str) -> Optional[dict[str, Any]]:
        query = """
            SELECT 
                c.placa, 
                c.nome, 
                c.numero_contato, 
                c.cpf_cnpj, 
                c.id_modelo_carro_c
            FROM 
                clientes c
            WHERE 
                c.placa = %s;
        """
        # [ASYNC] Tanto o gerenciador de contexto do cursor quanto execute/fetchone usam async/await
        async with self._conn.cursor() as cursor:
            await cursor.execute(query, (placa,))
            return await cursor.fetchone()

    async def get_parts_quote(self, id_modelo_carro: int, nome_pecas: list[str]) -> list[dict[str, Any]]:
        query = """
            SELECT
                p.nome_peca,
                p.valor,
                p.quantidade_por_carro,
                p.desconto_par,
                p.estoque
            FROM
                pecas p
            INNER JOIN
                modelos_carro mc ON p.id_modelo_carro_p = mc.id
            WHERE
                p.id_modelo_carro_p = %s AND p.nome_peca = ANY(%s);
        """
        async with self._conn.cursor() as cursor:
            # [ASYNC] nome_pecas deve ser uma list[str] para o psycopg adaptar corretamente ao ANY(%s)
            await cursor.execute(query, (id_modelo_carro, nome_pecas))
            return await cursor.fetchall()

    async def get_name_parts(self, id_modelo_carro: int) -> list[str]:
        query = """
            SELECT pecas.nome_peca 
            FROM pecas 
            WHERE pecas.id_modelo_carro_p = %s;
        """
        async with self._conn.cursor() as cursor:
            await cursor.execute(query, (id_modelo_carro,))
            dados = await cursor.fetchall()
            # [CORREÇÃO] Retorna list[str] em vez de set para compatibilidade com JSON (Redis) e ANY(%s)
            return [pecas['nome_peca'] for pecas in dados]
        
    # === MÉTODOS ADMINISTRATIVOS ===

    async def insert_client(
        self,
        placa: str,
        nome: str,
        id_modelo_carro_c: int,
        numero_contato: str,
        cpf_cnpj: str,
    ) -> int:
        query = """
            INSERT INTO clientes (placa, nome, id_modelo_carro_c, numero_contato, cpf_cnpj)
            VALUES (%s, %s, %s, %s, %s)
            RETURNING id;
        """
        async with self._conn.cursor() as cursor:
            await cursor.execute(
                query,
                (placa, nome, id_modelo_carro_c, numero_contato, cpf_cnpj),
            )
            novo_id = (await cursor.fetchone())["id"]
            await self._conn.commit()
            return novo_id

    async def insert_part(
        self,
        nome_peca: str,
        id_modelo_carro_p: int,
        valor: float,
        quantidade_por_carro: int,
        estoque: int,
        desconto_par: float,
    ) -> int:
        query = """
            INSERT INTO pecas (
                nome_peca, id_modelo_carro_p, valor, quantidade_por_carro, estoque, desconto_par
            )
            VALUES (%s, %s, %s, %s, %s, %s)
            RETURNING id;
        """
        async with self._conn.cursor() as cursor:
            await cursor.execute(
                query,
                (nome_peca, id_modelo_carro_p, valor, quantidade_por_carro, estoque, desconto_par),
            )
            novo_id = (await cursor.fetchone())["id"]
            await self._conn.commit()
            return novo_id

    async def get_low_stock_parts(self, limite: int = 10) -> list[dict[str, Any]]:
        query = """
            SELECT nome_peca, estoque
            FROM pecas
            WHERE estoque < %s
            ORDER BY estoque ASC, nome_peca ASC;
        """
        async with self._conn.cursor() as cursor:
            await cursor.execute(query, (limite,))
            return await cursor.fetchall()


    
