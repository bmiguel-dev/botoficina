import asyncio
import json
import re

import httpx
import pytest

# Ajuste o import se a classe estiver em outro arquivo
from service.servicesbot import WhatsAppSenderService

TOKEN = "token-falso-de-teste"
PHONE_ID = "123456789"
NUMERO = "5527999999999"

# Guarda a classe real ANTES de qualquer troca feita pelos testes
_RealAsyncClient = httpx.AsyncClient


def item(peca="pastilha de freio dianteira", descontado=269.80, cheio=142.00, estoque=10) -> dict:
    """Um item no formato que o QuoteCalculationService devolve."""
    return {
        "peca": peca,
        "valor_descontado": descontado,
        "valor_nao_descontado": cheio,
        "desconto": 5.00,
        "estoque_vs_demanda": estoque,
    }


# ------------------------------------------------------------- FIXTURES ----

@pytest.fixture
def sender() -> WhatsAppSenderService:
    # Instanciado já com credenciais falsas: nada aqui toca o .env real
    return WhatsAppSenderService()


@pytest.fixture(autouse=True)
def credenciais_falsas(monkeypatch):
    # autouse: vale para todos os testes deste arquivo.
    # Roda ANTES do fixture "sender", pois o __init__ lê o ambiente.
    monkeypatch.setenv("META_API_TOKEN", TOKEN)
    monkeypatch.setenv("META_PHONE_ID", PHONE_ID)


class FakeMeta:
    """Servidor falso da Meta: guarda o que o bot enviou e devolve a resposta combinada."""

    def __init__(self):
        self.requests: list[httpx.Request] = []
        self.responder = lambda request: httpx.Response(200, json={"messages": [{"id": "wamid.X"}]})

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        return self.responder(request)

    @property
    def body(self) -> dict:
        return json.loads(self.requests[0].content)


@pytest.fixture
def fake_meta(monkeypatch) -> FakeMeta:
    meta = FakeMeta()

    def client_falso(*args, **kwargs):
        # Mesmo AsyncClient de verdade, mas a "rede" é o FakeMeta
        return _RealAsyncClient(transport=httpx.MockTransport(meta.handler))

    monkeypatch.setattr(httpx, "AsyncClient", client_falso)
    return meta


def enviar(sender: WhatsAppSenderService, orcamentos=None) -> bool:
    return asyncio.run(sender.enviar_orcamento(NUMERO, orcamentos or [item()]))


# ------------------------------------------------------- ENVIO (sucesso) ----

def test_enviar_orcamento_sucesso(sender, fake_meta):
    assert enviar(sender) is True
    assert len(fake_meta.requests) == 1


def test_enviar_orcamento_url_e_headers(sender, fake_meta):
    enviar(sender)
    req = fake_meta.requests[0]
    assert req.method == "POST"
    assert str(req.url) == f"https://graph.facebook.com/v17.0/{PHONE_ID}/messages"
    assert req.headers["Authorization"] == f"Bearer {TOKEN}"


def test_enviar_orcamento_payload_no_formato_da_meta(sender, fake_meta):
    enviar(sender)
    body = fake_meta.body
    assert body["messaging_product"] == "whatsapp"
    assert body["to"] == NUMERO
    assert body["type"] == "text"
    assert "PASTILHA DE FREIO DIANTEIRA" in body["text"]["body"]


# --------------------------------------------------------- ENVIO (falhas) ----

@pytest.mark.parametrize("status", [400, 401, 500])
def test_enviar_orcamento_meta_recusa(sender, fake_meta, status):
    # 400 = formato ruim, 401 = token inválido/expirado, 500 = Meta fora do ar
    fake_meta.responder = lambda req: httpx.Response(status, json={"error": {"message": "x"}})
    assert enviar(sender) is False


@pytest.mark.parametrize("erro", [httpx.ConnectError, httpx.ConnectTimeout, httpx.ReadTimeout])
def test_enviar_orcamento_falha_de_rede(sender, fake_meta, erro):
    def responder(req):
        raise erro("falha simulada", request=req)

    fake_meta.responder = responder
    assert enviar(sender) is False


# --------------------------------------------------------- CONFIGURAÇÃO ----

def test_credenciais_ausentes_impedem_o_envio(monkeypatch):
    # Sem META_PHONE_ID o bot deve falhar com um erro claro,
    # e não tentar enviar para ".../v17.0/None/messages".
    monkeypatch.delenv("META_PHONE_ID", raising=False)
    s = WhatsAppSenderService()
    with pytest.raises(RuntimeError):
        asyncio.run(s.enviar_orcamento(NUMERO, [item()]))


# ------------------------------------------------ FORMATAÇÃO DO RECIBO ----

def test_recibo_estrutura_e_nome_em_maiusculo(sender):
    texto = sender._formatar_recibo_terminal([item()])
    linhas = texto.split("\n")
    assert linhas[0] == "```" and linhas[-1] == "```"   # fonte monoespaçada no WhatsApp
    assert "- PASTILHA DE FREIO DIANTEIRA" in texto


def test_recibo_total_soma_todos_os_itens(sender):
    texto = sender._formatar_recibo_terminal(
        [item(descontado=100.00), item("disco de freio", descontado=50.50)]
    )
    assert "TOTAL: R$ 150.50" in texto


def test_recibo_mostra_estoque(sender):
    assert "Estoque p/ 7 carros" in sender._formatar_recibo_terminal([item(estoque=7)])


def test_recibo_valor_sem_desconto_formatado_como_dinheiro(sender):
    # Sempre 2 casas decimais (antes saía "R$142.0"). O espaço depois do R$ é opcional.
    texto = sender._formatar_recibo_terminal([item(cheio=142.00)])
    assert re.search(r"Valor \(s/ desc\): R\$ ?142\.00", texto)