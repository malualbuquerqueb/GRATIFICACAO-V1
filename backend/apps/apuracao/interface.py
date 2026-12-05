"""Contrato da apuração com os outros componentes.

Coleta, publicação, recurso e pagamento importam só este módulo. O ciclo de
avaliação mora aqui: a normativa cadastra o mês, e este componente diz se
aquele mês ainda aceita lançamento.

O resultado calculado também sai por aqui. A publicação automática não chama o
app publicacao: aquele app lê ``competencias_publicadas``, ``resultados_publicados``
e ``resultado_do_avaliado``. A chamada inversa fecharia um ciclo entre os dois.
A competência homologada fica com situacao "publicada" na própria apuração.

Não importe apps.apuracao.models de fora deste app.
"""

from .calculo import (
    IndicadorApurado,
    ResultadoApurado,
    recalcular_avaliado,
    resultado_do_avaliado,
    resultados_publicados,
)
from .models import Ciclo, Homologacao, SituacaoApuracao, StatusCiclo

__all__ = [
    "IndicadorApurado",
    "ResultadoApurado",
    "ciclo_aberto",
    "competencias_publicadas",
    "data_publicacao",
    "recalcular_avaliado",
    "resultado_do_avaliado",
    "resultados_publicados",
]


def ciclo_aberto(ano, mes):
    """Diz se a competência tem ciclo aberto.

    Sem ciclo, ou com ciclo encerrado, devolve False. Ano ou mês que não
    sejam números também devolvem False.
    """
    try:
        ano_i = int(ano)
        mes_i = int(mes)
    except (TypeError, ValueError):
        return False
    return Ciclo.objects.filter(
        ano=ano_i,
        mes=mes_i,
        status=StatusCiclo.ABERTO,
    ).exists()


def competencias_publicadas():
    """Competências já publicadas, da mais recente para a mais antiga.

    Cada item traz ano, mês e o instante da publicação. A publicação consulta
    esta lista; não lê o model de homologação direto.
    """
    consulta = Homologacao.objects.filter(situacao=SituacaoApuracao.PUBLICADA).order_by(
        "-ano",
        "-mes",
    )
    return [
        {"ano": item.ano, "mes": item.mes, "publicada_em": item.publicada_em}
        for item in consulta
    ]


def data_publicacao(ano, mes):
    """Instante da publicação da competência, ou None se ela não está publicada.

    O recurso conta o prazo de 5 dias corridos a partir desta data. Ano ou mês
    que não sejam números também devolvem None.
    """
    try:
        ano_i = int(ano)
        mes_i = int(mes)
    except (TypeError, ValueError):
        return None
    return (
        Homologacao.objects.filter(
            ano=ano_i,
            mes=mes_i,
            situacao=SituacaoApuracao.PUBLICADA,
        )
        .values_list("publicada_em", flat=True)
        .first()
    )
