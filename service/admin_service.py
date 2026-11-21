import logging
from psycopg import errors as pg_errors
from schemas.cadastro import CadastroClienteSchema, CadastroPecaSchema
from repositorio import BotRepository
from service.servicesbot import WhatsAppSenderService
from cache import (
    set_admin_state,
    clear_admin_state,
    invalidate_cached_parts,
)
from pydantic import ValidationError
logger = logging.getLogger(__name__)

# === ESTADOS DA SESSÃO ADM (REDIS) ===
STATE_MENU_PRINCIPAL = "MENU_PRINCIPAL"
STATE_AGUARDANDO_PECA = "AGUARDANDO_PECA"
STATE_POS_PECA = "POS_PECA"
STATE_AGUARDANDO_CLIENTE = "AGUARDANDO_CLIENTE"
STATE_POS_CLIENTE = "POS_CLIENTE"
STATE_POS_ESTOQUE = "POS_ESTOQUE"

# === MENSAGENS DO FLUXO ===
MSG_MENU_PRINCIPAL = (
    "1- Cadastro de peça\n"
    "2- Cadastro de cliente\n"
    "3- Estoque\n"
    "4- Sair do modo ADM"
)

MSG_INSTRUCAO_PECA = (
    "Para realizar o cadastro da peca você digitara em sequencia os seguintes dados "
    "e separados por vírgula: nome da peca ,id modelo carro, valor, quantidade por carro, "
    "estoque, desconto na compra de peças para mais de um carro."
)

MSG_POS_PECA = (
    "Peça cadastrada\n"
    "Deseja cadastrar outra peça pressione 1\n"
    "Deseja voltar ao menu do Bot pressione 2\n"
    "Deseja sair do modo ADM pressione 3"
)

MSG_INSTRUCAO_CLIENTE = (
    "Para realizar o cadastro do cliente você digitara em sequencia os seguintes dados "
    "e separados por vírgula: Placa, nome,id modelo carro c, numero contato, cpf e cnpj."
)

MSG_POS_CLIENTE = (
    "Cliente cadastrado\n"
    "Deseja cadastrar outro cliente pressione 1\n"
    "Deseja voltar ao menu do Bot pressione 2\n"
    "Deseja sair do modo ADM pressione 3"
)

# === SERVIÇO ADMINISTRATIVO ===
class AdminService:
    """Responsável pelo fluxo interativo administrativo no self-chat do dono."""

    def __init__(self, repositorio: BotRepository, sender: WhatsAppSenderService):
        self._repositorio = repositorio
        self._sender = sender
        self._handlers = {
            STATE_MENU_PRINCIPAL: self._tratar_menu_principal,
            STATE_AGUARDANDO_PECA: self._processar_cadastro_peca,
            STATE_POS_PECA: self._tratar_pos_peca,
            STATE_AGUARDANDO_CLIENTE: self._processar_cadastro_cliente,
            STATE_POS_CLIENTE: self._tratar_pos_cliente,
            STATE_POS_ESTOQUE: self._tratar_pos_estoque,
        }

    async def handle_message(
        self,
        numero_admin: str,
        texto: str,
        estado_atual: str | None,
        forcar_menu: bool = False,
    ) -> None:
        """Ponto de entrada único chamado pelo BotOrchestrator."""
        if forcar_menu:
            await self._abrir_menu_principal(numero_admin)
            return

        handler = self._handlers.get(estado_atual)
        if handler:
            await handler(numero_admin, texto.strip())

    # === NAVEGAÇÃO DOS MENUS ===

    async def _abrir_menu_principal(self, numero_admin: str) -> None:
        await set_admin_state(numero_admin, STATE_MENU_PRINCIPAL)
        await self._sender.send_text(numero_admin, MSG_MENU_PRINCIPAL)

    async def _sair_modo_adm(self, numero_admin: str) -> None:
        await clear_admin_state(numero_admin)
        await self._sender.send_text(numero_admin, "Modo ADM encerrado.")

    async def _tratar_menu_principal(self, numero_admin: str, opcao: str) -> None:
        if opcao == "1":
            await set_admin_state(numero_admin, STATE_AGUARDANDO_PECA)
            await self._sender.send_text(numero_admin, MSG_INSTRUCAO_PECA)
        elif opcao == "2":
            await set_admin_state(numero_admin, STATE_AGUARDANDO_CLIENTE)
            await self._sender.send_text(numero_admin, MSG_INSTRUCAO_CLIENTE)
        elif opcao == "3":
            await self._consultar_estoque_baixo(numero_admin)
        elif opcao == "4":
            await self._sair_modo_adm(numero_admin)
        else:
            await self._sender.send_text(numero_admin, f"Opção inválida.\n\n{MSG_MENU_PRINCIPAL}")

    async def _tratar_pos_peca(self, numero_admin: str, opcao: str) -> None:
        if opcao == "1":
            await set_admin_state(numero_admin, STATE_AGUARDANDO_PECA)
            await self._sender.send_text(numero_admin, MSG_INSTRUCAO_PECA)
        elif opcao == "2":
            await self._abrir_menu_principal(numero_admin)
        elif opcao == "3":
            await self._sair_modo_adm(numero_admin)
        else:
            await self._sender.send_text(numero_admin, "Opção inválida. Digite 1, 2 ou 3.")

    async def _tratar_pos_cliente(self, numero_admin: str, opcao: str) -> None:
        if opcao == "1":
            await set_admin_state(numero_admin, STATE_AGUARDANDO_CLIENTE)
            await self._sender.send_text(numero_admin, MSG_INSTRUCAO_CLIENTE)
        elif opcao == "2":
            await self._abrir_menu_principal(numero_admin)
        elif opcao == "3":
            await self._sair_modo_adm(numero_admin)
        else:
            await self._sender.send_text(numero_admin, "Opção inválida. Digite 1, 2 ou 3.")

    async def _tratar_pos_estoque(self, numero_admin: str, opcao: str) -> None:
        if opcao == "1":
            await self._abrir_menu_principal(numero_admin)
        elif opcao == "2":
            await self._sair_modo_adm(numero_admin)
        else:
            await self._sender.send_text(numero_admin, "Opção inválida. Digite 1 ou 2.")

    # === REGRAS DE NEGÓCIO E PERSISTÊNCIA ===

    async def _processar_cadastro_peca(self, numero_admin: str, entrada: str) -> None:
        partes = [campo.strip() for campo in entrada.split(",")]
        if len(partes) != 6:
            await self._sender.send_text(
                numero_admin,
                "Formato inválido. Envie os 6 campos separados por vírgula:\n"
                "nome da peca, id modelo carro, valor, quantidade por carro, estoque, desconto",
            )
            return

        try:
            peca_validada = CadastroPecaSchema(
                nome_peca=partes[0],
                id_modelo_carro=partes[1],
                valor=partes[2],
                quantidade_por_carro=partes[3],
                estoque=partes[4],
                desconto_par=partes[5],
            )
        except ValidationError as e:
            erro_msg = e.errors()[0]["msg"].replace("Value error, ", "")
            await self._sender.send_text(numero_admin, f"Dados inválidos: {erro_msg}")
            return

        try:
            await self._repositorio.insert_part(
                nome_peca=peca_validada.nome_peca,
                id_modelo_carro_p=peca_validada.id_modelo_carro,
                valor=peca_validada.valor,
                quantidade_por_carro=peca_validada.quantidade_por_carro,
                estoque=peca_validada.estoque,
                desconto_par=peca_validada.desconto_par,
            )
        except pg_errors.ForeignKeyViolation:
            await self._sender.send_text(
                numero_admin,
                f"O modelo de carro ID {peca_validada.id_modelo_carro} não existe no cadastro.",
            )
            return
        except pg_errors.UniqueViolation:
            await self._sender.send_text(
                numero_admin,
                f"A peça '{peca_validada.nome_peca}' já está cadastrada para esse modelo de carro.",
            )
            return

        await invalidate_cached_parts(peca_validada.id_modelo_carro)
        await set_admin_state(numero_admin, STATE_POS_PECA)
        await self._sender.send_text(numero_admin, MSG_POS_PECA)

    async def _processar_cadastro_cliente(self, numero_admin: str, entrada: str) -> None:
        partes = [campo.strip() for campo in entrada.split(",")]
        if len(partes) != 5:
            await self._sender.send_text(
                numero_admin,
                "Formato inválido. Envie os 5 campos separados por vírgula:\n"
                "Placa, nome, id modelo carro c, numero contato, cpf/cnpj",
            )
            return

        try:
            cliente_validado = CadastroClienteSchema(
                placa=partes[0],
                nome=partes[1],
                id_modelo_carro_c=partes[2],
                numero_contato=partes[3],
                cpf_cnpj=partes[4],
            )
        except ValidationError as e:
            erro_msg = e.errors()[0]["msg"].replace("Value error, ", "")
            await self._sender.send_text(numero_admin, f"Dados inválidos: {erro_msg}")
            return

        try:
            await self._repositorio.insert_client(
                placa=cliente_validado.placa,
                nome=cliente_validado.nome,
                id_modelo_carro_c=cliente_validado.id_modelo_carro_c,
                numero_contato=cliente_validado.numero_contato,
                cpf_cnpj=cliente_validado.cpf_cnpj,
            )
        except pg_errors.UniqueViolation:
            await self._sender.send_text(
                numero_admin,
                f"A placa {cliente_validado.placa} já está cadastrada no sistema.",
            )
            return
        except pg_errors.ForeignKeyViolation:
            await self._sender.send_text(
                numero_admin,
                f"O modelo de carro ID {cliente_validado.id_modelo_carro_c} não existe.",
            )
            return

        await set_admin_state(numero_admin, STATE_POS_CLIENTE)
        await self._sender.send_text(numero_admin, MSG_POS_CLIENTE)

    async def _consultar_estoque_baixo(self, numero_admin: str) -> None:
        pecas_baixas = await self._repositorio.get_low_stock_parts(limite=10)

        linhas = ["-----PEÇAS ESTOQUE BAIXO-------"]
        if not pecas_baixas:
            linhas.append("Nenhuma peça com menos de 10 unidades.")
        else:
            for item in pecas_baixas:
                linhas.append(f"{item['nome_peca']} ---- {item['estoque']}")

        linhas.append("----------------------------------------")
        linhas.append("pressione 1 para voltar ao menu principal")
        linhas.append("pressione 2 para sair do modo ADM")

        await set_admin_state(numero_admin, STATE_POS_ESTOQUE)
        await self._sender.send_text(numero_admin, "\n".join(linhas))