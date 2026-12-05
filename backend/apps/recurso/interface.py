"""Contrato do recurso com o pagamento.

O pagamento importa só este módulo para deixar de fora da remessa quem ainda
tem recurso sem julgamento. Não importe apps.recurso.models de fora deste app.
"""

from .models import Recurso, StatusRecurso

__all__ = ["avaliados_com_recurso_aberto"]


def avaliados_com_recurso_aberto(ano, mes):
    """Ids dos avaliados com recurso ainda não julgado na competência.

    Cada avaliado entra uma vez, mesmo com mais de um indicador em aberto.
    Ano ou mês que não sejam números devolvem lista vazia. Recurso já
    deferido ou indeferido não entra: a publicação segue no ar.
    """
    try:
        ano_i = int(ano)
        mes_i = int(mes)
    except (TypeError, ValueError):
        return []
    return list(
        Recurso.objects.filter(ano=ano_i, mes=mes_i, status=StatusRecurso.ABERTO)
        .order_by("avaliado_id")
        .values_list("avaliado_id", flat=True)
        .distinct()
    )
