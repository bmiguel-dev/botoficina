import re
from pydantic import BaseModel, Field, field_validator

from validate_docbr import CPF, CNPJ

_cpf_validator = CPF()
_cnpj_validator = CNPJ()

class CadastroPecaSchema(BaseModel):
    nome_peca: str = Field(min_length=2, max_length=100)
    id_modelo_carro: int = Field(gt=0)
    valor: float = Field(gt=0)
    quantidade_por_carro: int = Field(ge=1)
    estoque: int = Field(ge=0)
    desconto_par: float = Field(ge=0, le=100)

    @field_validator("nome_peca")
    @classmethod
    def normalizar_nome(cls, v: str) -> str:
        return v.strip().upper()


class CadastroClienteSchema(BaseModel):
    placa: str
    nome: str = Field(min_length=2, max_length=100)
    id_modelo_carro_c: int = Field(gt=0)
    numero_contato: str
    cpf_cnpj: str

    @field_validator("placa")
    @classmethod
    def validar_placa(cls, v: str) -> str:
        placa_limpa = v.strip().upper().replace("-", "")
        if not re.fullmatch(r"[A-Z]{3}[0-9][A-Z0-9][0-9]{2}", placa_limpa):
            raise ValueError("Placa inválida. Use o formato ABC1234 ou ABC1D23.")
        return placa_limpa

    @field_validator("numero_contato")
    @classmethod
    def validar_telefone(cls, v: str) -> str:
        digitos = re.sub(r"\D", "", v)
        if len(digitos) < 10 or len(digitos) > 13:
            raise ValueError("Telefone inválido. Informe DDI + DDD + número (ex: 5527999998888).")
        return digitos

    @field_validator("cpf_cnpj")
    @classmethod
    def validar_cpf_cnpj(cls, v: str) -> str:
        digitos = re.sub(r"\D", "", v)

        if len(digitos) == 11:
            if not _cpf_validator.validate(digitos):
                raise ValueError("CPF inválido: os dígitos verificadores não conferem.")
            return digitos

        if len(digitos) == 14:
            if not _cnpj_validator.validate(digitos):
                raise ValueError("CNPJ inválido: os dígitos verificadores não conferem.")
            return digitos

        raise ValueError("Documento inválido: informe 11 dígitos para CPF ou 14 para CNPJ.")