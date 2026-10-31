from typing import  Any
from psycopg2.extensions import connection

class BotRepository:
    def __init__(self, db_connection : connection):
        self._conn = db_connection

    def get_client_by_license_plate(self, placa: str) -> list[str, Any]:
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
        with self._conn.cursor() as cursor:
            cursor.execute(query, placa)
            return cursor.fetchall()

    def get_parts_quote(self, id_modelo_carro: int, nome_pecas: list[str]) -> list[dict[str, Any]]:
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
                modelos_carro mc ON p.id_modelo_carro = mc.id
            WHERE
                p.id_modelo_carro = %s AND p.nome_peca = ANY(%s);
        """
        
        

        with self._conn.cursor() as cursor:
            cursor.execute(query, (id_modelo_carro, nome_pecas))
            return cursor.fetchall()
    
    def get_name_parts(self , id_modelo_carro : int) -> list[str] | list:
        query = '''SELECT pecas.nome_peca FROM pecas 
        WHERE pecas
        ,.id_modelo_carro = %s'''
        with self._conn.cursor() as cursor:
            cursor.execute(query,(id_modelo_carro, ))
            dados = cursor.fetchall()
            return [pecas['nome_peca'] for pecas in dados ]

class RegisterRepository:
    def __init__(self, db_connection : connection):
        self.conn = db_connection

    def get_client(self, placa: str, nome: str, id_modelo_carro_c: int, numero_contato: int, cpf_cnpj: str) -> int:
        query = """
            INSERT INTO clientes (placa, nome, id_modelo_carro_c, numero_contato, cpf_cnpj)
            VALUES (%s, %s, %s, %s, %s)
            RETURNING id;
        """
        with self.conn.cursor() as cursor:
            cursor.execute(query, (placa, nome, id_modelo_carro_c, numero_contato, cpf_cnpj))
            novo_id = cursor.fetchone()['id']
            self.conn.commit() 
            return novo_id
            
    
