import pytest
from unittest.mock import MagicMock

from utils import NenhumaPecaEncontrada
from service.servicesbot import QuoteCalculationService


def make_peca(
    nome="PASTILHA DE FREIO DIANTEIRA",
    valor=142.00,
    qtd=1,
    desconto=5.00,
    estoque=10,
) -> dict:
    """Monta uma linha como o repositório devolve do banco."""
    return {
        "nome_peca": nome,
        "valor": valor,
        "quantidade_por_carro": qtd,
        "desconto_par": desconto,
        "estoque": estoque,
    }


def money(valor: float):
    """Compara dinheiro com tolerância de 1 centavo (evita erro de float)."""
    return pytest.approx(valor, abs=0.01)


# ------------------------------------------------------------- SUCESSO ----

def test_calculate_budget_sucesso(calculator_service: QuoteCalculationService):
    # Regra do negócio: o desconto só vale na compra para MAIS DE UM carro,
    # então o orçamento é calculado para 2 carros: valor com desconto * (qtd_por_carro * 2).
    # 142 - 5% = 134.90 -> 134.90 * (1 * 2) = 269.80
    orcamento = calculator_service.calculate_budget(1, ["PASTILHA DE FREIO DIANTEIRA"])

    assert len(orcamento) == 1
    assert orcamento[0]["peca"] == "PASTILHA DE FREIO DIANTEIRA"
    assert orcamento[0]["valor_descontado"] == money(269.80)
    assert orcamento[0]["valor_nao_descontado"] == money(142.00)
    assert orcamento[0]["desconto"] == 5.00
    assert orcamento[0]["estoque_vs_demanda"] == 10


def test_calculate_budget_calcula_para_dois_carros(
    calculator_service: QuoteCalculationService, mock_repo: MagicMock
):
    # AMORTECEDOR DIANTEIRO usa 2 unidades por carro. Orçamento para 2 carros:
    # 340 - 8% = 312.80 por unidade -> 312.80 * (2 unidades * 2 carros) = 1251.20
    mock_repo.get_parts_quote.return_value = [
        make_peca("AMORTECEDOR DIANTEIRO", valor=340.00, qtd=2, desconto=8.00)
    ]
    orcamento = calculator_service.calculate_budget(1, ["AMORTECEDOR DIANTEIRO"])
    assert orcamento[0]["valor_descontado"] == money(1251.20)


def test_calculate_budget_desconto_percentual_correto(
    calculator_service: QuoteCalculationService, mock_repo: MagicMock
):
    # Independe de multiplicador: 5% de desconto deve valer 95% do preço sem desconto.
    mock_repo.get_parts_quote.return_value = [make_peca(desconto=0.00)]
    sem_desconto = calculator_service.calculate_budget(1, ["PASTILHA DE FREIO DIANTEIRA"])

    mock_repo.get_parts_quote.return_value = [make_peca(desconto=5.00)]
    com_desconto = calculator_service.calculate_budget(1, ["PASTILHA DE FREIO DIANTEIRA"])

    assert com_desconto[0]["valor_descontado"] == money(
        sem_desconto[0]["valor_descontado"] * 0.95
    )


def test_calculate_budget_varias_pecas(
    calculator_service: QuoteCalculationService, mock_repo: MagicMock
):
    mock_repo.get_parts_quote.return_value = [
        make_peca("PASTILHA DE FREIO DIANTEIRA"),
        make_peca("DISCO DE FREIO DIANTEIRO", valor=160.00, qtd=2, desconto=10.00),
    ]
    orcamento = calculator_service.calculate_budget(
        1, ["PASTILHA DE FREIO DIANTEIRA", "DISCO DE FREIO DIANTEIRO"]
    )
    assert len(orcamento) == 2
    assert {item["peca"] for item in orcamento} == {
        "PASTILHA DE FREIO DIANTEIRA",
        "DISCO DE FREIO DIANTEIRO",
    }


# -------------------------------------------------------------- ESTOQUE ----

@pytest.mark.parametrize(
    "estoque, qtd, esperado",
    [
        (10, 1, 10),  # 10 peças, 1 por carro -> 10 carros
        (3, 2, 1),    # 3 peças, 2 por carro  -> 1 carro
        (1, 2, 0),    # estoque insuficiente para 1 carro
        (0, 1, 0),    # sem estoque
    ],
)
def test_calculate_budget_estoque_vs_demanda(
    calculator_service: QuoteCalculationService,
    mock_repo: MagicMock,
    estoque,
    qtd,
    esperado,
):
    mock_repo.get_parts_quote.return_value = [make_peca(qtd=qtd, estoque=estoque)]
    orcamento = calculator_service.calculate_budget(1, ["PASTILHA DE FREIO DIANTEIRA"])
    assert orcamento[0]["estoque_vs_demanda"] == esperado


# ---------------------------------------------------------------- ERROS ----

def test_calculate_budget_nenhuma_peca(
    calculator_service: QuoteCalculationService, mock_repo: MagicMock
):
    mock_repo.get_parts_quote.return_value = []
    with pytest.raises(NenhumaPecaEncontrada):
        calculator_service.calculate_budget(1, ["PECA_INEXISTENTE"])