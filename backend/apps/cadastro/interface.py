"""Interface pública do Cadastro de Avaliados e Unidades.

Os demais componentes (apuração, coleta, recurso...) importam somente este módulo
(contrato do import-linter).

- vinculos_unidade_pessoa(): vínculo atual pessoa-unidade dos avaliados (apuração).
- escopo_do_request(request): o que quem fez a requisição pode ver. Ex.: a publicação
  mostra só os resultados de `escopo_do_request(request).unidade_ids()`.
- avaliado_do_request(request): a pessoa ativa ligada ao login, para a consulta
  da própria pontuação.
"""

from .escopo import Escopo, escopo_do_request, pessoa_do_request
from .services import vinculos_unidade_pessoa

__all__ = [
    "Escopo",
    "avaliado_do_request",
    "escopo_do_request",
    "vinculos_unidade_pessoa",
]


def avaliado_do_request(request):
    """Avaliado ativo ligado a quem fez a requisição, ou None.

    Devolve só os identificadores. A publicação usa isto para não misturar
    a nota de uma pessoa com a de outra.
    """
    pessoa = pessoa_do_request(request)
    if pessoa is None:
        return None
    return {
        "id": pessoa.id,
        "nome": pessoa.nome,
        "unidade_id": pessoa.unidade_id or "",
        "distrito_id": pessoa.distrito_id or "",
    }
