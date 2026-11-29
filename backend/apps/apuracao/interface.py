"""Contrato da apuração com os outros componentes.

Coleta e os demais importam só este módulo. O ciclo de avaliação mora aqui:
a normativa cadastra o mês, e este componente diz se aquele mês ainda aceita
lançamento. Não importe apps.apuracao.models de fora deste app.
"""

from .models import Ciclo, StatusCiclo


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
