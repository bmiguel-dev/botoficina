from typing import  Any
from psycopg2.extensions import connection

class RepositorioBot:
    def __init__(self, db_connection : connection):
        self.conn = db_connection

    def get_client_by_license_plate(self, placas: list[str]) -> list[str, Any]:
        cursor = self.conn.cursor()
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
                c.placa = ANY(%s);
        """
        with self.conn.cursor() as cursor:
            cursor.execute(query, placas)
            return cursor.fetchall()

    def get_parts_by_model(self, id_modelo_carro: int, nome_peca: str) -> list[dict[str, Any]]:
        query = """
            SELECT
                p.nome_peca,
                p.valor,
                p.quantidade_por_carro,
                p.estoque,
                p.desconto_par,
                mc.nome_modelo,
                mc.ano_carro
            FROM
                pecas p
            INNER JOIN
                modelos_carro mc ON p.id_modelo_carro = mc.id
            WHERE
                p.id_modelo_carro = %s AND p.nome_peca ILIKE %s;
        """
        
        pesquisar_termo= f"%{nome_peca}%"

        with self.conn.cursor() as cursor:
            cursor.execute(query, (id_modelo_carro, pesquisar_termo))
            return cursor.fetchall()
            
    
