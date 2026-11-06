import pytest
from unittest.mock import MagicMock

from utils import PlacaNaoEncontradaError
from service.servicesbot import MessageAnalyzerService


# ---------------------------------------------------------------- PLACA ----

@pytest.mark.parametrize(
    "texto, esperado",
    [
        ("ABC1234", "ABC1234"),
        ("minha placa é ABC-1234", "ABC1234"),
        ("abc1234", "ABC1234"),               # minúscula
        ("ABC1D23", "ABC1D23"),               # padrão Mercosul
        ("minha placa é abc1d23", "ABC1D23"),  # Mercosul + minúscula + frase
    ],
)
def test_get_licence_plate_valida(analyzer_service: MessageAnalyzerService, texto, esperado):
    assert analyzer_service.get_licence_plate(texto) == esperado


@pytest.mark.parametrize(
    "texto",
    [
        "bom dia, preciso de pecas",
        "",
        None,        # o parser devolve None quando a mensagem não é texto (ex.: foto)
        "ABC12",     # placa incompleta
    ],
)
def test_get_licence_plate_invalida(analyzer_service: MessageAnalyzerService, texto):
    assert analyzer_service.get_licence_plate(texto) is None


# ---------------------------------------------------------------- PEÇAS ----

@pytest.mark.parametrize(
    "texto",
    [
        "preciso de um filtro de oleo",   # sem acento
        "preciso de um filtro de óleo",   # com acento
        "FILTRO DE ÓLEO",                 # maiúsculo
    ],
)
def test_get_parts_car_ignora_acento_e_caixa(analyzer_service: MessageAnalyzerService, texto):
    # O catálogo do banco real tem "ÓLEO" com acento (ver seed do database.py).
    # Se este teste falhar, o cliente digitando sem acento não recebe orçamento.
    pecas = analyzer_service.get_parts_car(texto, 1)
    assert "FILTRO DE ÓLEO" in pecas


@pytest.mark.parametrize("texto", ["AMORTECEDO", "AMORTECEDO DIANTERO", "amortecedr dianteiro"])
def test_get_parts_car_ortografia_errada_thefuzz(analyzer_service: MessageAnalyzerService, texto):
    # Erro de digitação deve casar com "AMORTECEDOR DIANTEIRO" (fuzzy match)
    pecas = analyzer_service.get_parts_car(texto, 1)
    assert "AMORTECEDOR DIANTEIRO" in pecas


def test_get_parts_car_multiplas_pecas(analyzer_service: MessageAnalyzerService):
    pecas = analyzer_service.get_parts_car("quero pastila de freio e o amortecedor", 1)
    assert "PASTILHA DE FREIO DIANTEIRA" in pecas
    assert "AMORTECEDOR DIANTEIRO" in pecas


def test_get_parts_car_sem_peca_na_mensagem(analyzer_service: MessageAnalyzerService):
    # Falso positivo do fuzzy: conversa comum não pode virar orçamento.
    pecas = analyzer_service.get_parts_car("bom dia, tudo bem?", 1)
    assert not pecas


def test_get_parts_car_bom_dia_nao_vira_dianteiro(analyzer_service: MessageAnalyzerService):
    # Regressão: "dia" está escrito dentro de "DIANTEIRO". Só a peça pedida pode voltar.
    pecas = analyzer_service.get_parts_car("bom dia! preciso de pastilha de freio", 1)
    assert pecas == ["PASTILHA DE FREIO DIANTEIRA"]


def test_get_parts_car_disco_de_freio_nao_traz_pastilha(analyzer_service: MessageAnalyzerService):
    # "freio" aparece em duas peças; ele sozinho não pode puxar a peça errada.
    pecas = analyzer_service.get_parts_car("quero disco de freio", 1)
    assert pecas == ["DISCO DE FREIO DIANTEIRO"]


@pytest.mark.parametrize("texto", ["freio", "dianteiro"])
def test_get_parts_car_palavra_ambigua_sozinha_nao_escolhe_peca(
    analyzer_service: MessageAnalyzerService, texto
):
    # Palavra que existe em várias peças não identifica nenhuma delas sozinha.
    assert analyzer_service.get_parts_car(texto, 1) == []


def test_get_parts_car_nao_repete_peca(analyzer_service: MessageAnalyzerService):
    pecas = analyzer_service.get_parts_car("amortecedor amortecedor dianteiro", 1)
    assert len(pecas) == len(set(pecas))


def test_get_parts_car_consulta_catalogo_do_carro_certo(
    analyzer_service: MessageAnalyzerService, mock_repo: MagicMock
):
    analyzer_service.get_parts_car("filtro de oleo", 7)
    args, kwargs = mock_repo.get_name_parts.call_args
    assert 7 in args or 7 in kwargs.values()


# -------------------------------------------------------------- CLIENTE ----

def test_get_client_sucesso(analyzer_service: MessageAnalyzerService, mock_repo: MagicMock):
    cliente = analyzer_service.get_client("ABC1234")
    assert cliente["nome"] == "João Silva"
    assert cliente["id_modelo_carro_c"] == 1
    mock_repo.get_client_by_license_plate.assert_called_once_with(placa="ABC1234")


def test_get_client_placa_nao_encontrada(
    analyzer_service: MessageAnalyzerService, mock_repo: MagicMock
):
    mock_repo.get_client_by_license_plate.return_value = None
    with pytest.raises(PlacaNaoEncontradaError):
        analyzer_service.get_client("XYZ9999")