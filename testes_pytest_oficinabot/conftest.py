import pytest
from unittest.mock import MagicMock, create_autospec

from service.servicesbot import (
    MessageAnalyzerService,
    QuoteCalculationService,
    WhatsAppParserService,
)
from repositorio import BotRepository


@pytest.fixture
def mock_repo() -> MagicMock:
    """
    Repositório FALSO: nenhuma conexão com o banco é feita.

    create_autospec copia a "forma" real do BotRepository:
      - se o service chamar um método que não existe -> AttributeError
      - se o service chamar um método com argumentos errados -> TypeError
    Ou seja, o teste quebra quando o service e o repositório estiverem
    desalinhados, que é exatamente o tipo de falha que queremos enxergar.
    """
    repo = create_autospec(BotRepository, instance=True)

    repo.get_client_by_license_plate.return_value = {
        "placa": "ABC1234",
        "nome": "João Silva",
        "numero_contato": "5527998987355",
        "cpf_cnpj": "12345678901",
        "id_modelo_carro_c": 1,
    }

    # Mesmos nomes (com acento) que o seed do database.py grava no banco real.
    repo.get_name_parts.return_value = [
        "PASTILHA DE FREIO DIANTEIRA",
        "FILTRO DE ÓLEO",
        "AMORTECEDOR DIANTEIRO",
        "DISCO DE FREIO DIANTEIRO",
    ]

    repo.get_parts_quote.return_value = [
        {
            "nome_peca": "PASTILHA DE FREIO DIANTEIRA",
            "valor": 142.00,
            "quantidade_por_carro": 1,
            "desconto_par": 5.00,
            "estoque": 10,
        }
    ]
    return repo


@pytest.fixture
def analyzer_service(mock_repo) -> MessageAnalyzerService:
    return MessageAnalyzerService(mock_repo)


@pytest.fixture
def calculator_service(mock_repo) -> QuoteCalculationService:
    return QuoteCalculationService(mock_repo)


@pytest.fixture
def parser_service() -> WhatsAppParserService:
    return WhatsAppParserService()