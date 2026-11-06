import pytest
from service.servicesbot import WhatsAppParserService


def payload_com_messages(messages: list) -> dict:
    """Monta o payload no formato do webhook da Meta."""
    return {"entry": [{"changes": [{"value": {"messages": messages}}]}]}


# Payloads que NÃO podem derrubar o webhook (a Meta manda coisa estranha às vezes)
PAYLOADS_INVALIDOS = [
    {},
    {"entry": []},
    {"entry": [{"changes": []}]},
    {"entry": [{"changes": [{"value": {}}]}]},
    {"entry": [{"changes": [{"value": {"statuses": [{"status": "read"}]}}]}]},
]


def test_get_message_texto_valido(parser_service: WhatsAppParserService):
    payload = payload_com_messages([{"type": "text", "text": {"body": "Minha placa é ABC1234"}}])
    assert parser_service.get_message(payload) == "Minha placa é ABC1234"


def test_get_message_nao_texto(parser_service: WhatsAppParserService):
    # Foto, áudio etc. devem retornar None
    payload = payload_com_messages([{"type": "image", "image": {"id": "12345"}}])
    assert parser_service.get_message(payload) is None


@pytest.mark.parametrize("payload", PAYLOADS_INVALIDOS)
def test_get_message_payload_invalido(parser_service: WhatsAppParserService, payload):
    assert parser_service.get_message(payload) is None


def test_get_number_valido(parser_service: WhatsAppParserService):
    payload = payload_com_messages([{"from": "5527999999999"}])
    assert parser_service.get_number(payload) == "5527999999999"


@pytest.mark.parametrize("payload", PAYLOADS_INVALIDOS)
def test_get_number_payload_invalido(parser_service: WhatsAppParserService, payload):
    # Inclui o webhook de status (read/delivered), que não tem "messages"
    assert parser_service.get_number(payload) is None