from fastapi import Request, status
from fastapi.responses import JSONResponse
from .erros import *

def erro_repositorio (requisicao : Request, erro : RepositorioFalhouError ):#500
    return JSONResponse(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, content= {"erro": str(erro) })


def erro_placa_nao_encontrada (requisicicao: Request, erro: PlacaNaoEncontradaError):#422
    return JSONResponse(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT , content={"erro": "Dados Inválidos", "detalhes": [{"campo": e["loc"][-1], "mensagem":e["msg"].replace("Value error, ", ""), "Enviado": e.get("input")} for e in erro.errors()]})

def erro_nenhuma_peca_encontrada(requisicicao: Request, erro: NenhumaPecaEncontrada):#404
    return JSONResponse(status_code=status.HTTP_404_NOT_FOUND , content={"erro":str(erro)})


