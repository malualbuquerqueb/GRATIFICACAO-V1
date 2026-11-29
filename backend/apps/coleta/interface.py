"""Contrato da coleta com a apuração.

A apuração importa só este módulo para ler o que foi lançado. Este arquivo não
importa a apuração: quem precisa saber se o ciclo está aberto é o services,
via apps.apuracao.interface. Os dois contratos não se importam.
"""

from dataclasses import dataclass
from decimal import Decimal

from .models import RegistroIndicador


@dataclass(frozen=True)
class RegistroColetado:
    id: int
    ano: int
    mes: int
    avaliado_id: str
    avaliado_nome: str
    unidade_id: str
    distrito_id: str
    indicador_id: int
    indicador_codigo: str
    indicador_nome: str
    valor: Decimal | None
    meta: Decimal | None
    status: str


def registros_da_competencia(ano, mes):
    """Lançamentos da competência, com valor, avaliado e indicador.

    Inclui rascunho e enviado, e também registro sem valor: a apuração decide
    o que entra na nota. Ano ou mês que não sejam números devolvem lista vazia.
    """
    try:
        ano_i = int(ano)
        mes_i = int(mes)
    except (TypeError, ValueError):
        return []
    consulta = RegistroIndicador.objects.filter(ano=ano_i, mes=mes_i).order_by(
        "avaliado_id",
        "indicador_codigo",
        "id",
    )
    return [
        RegistroColetado(
            id=registro.id,
            ano=registro.ano,
            mes=registro.mes,
            avaliado_id=registro.avaliado_id,
            avaliado_nome=registro.avaliado_nome,
            unidade_id=registro.unidade_id,
            distrito_id=registro.distrito_id,
            indicador_id=registro.indicador_id,
            indicador_codigo=registro.indicador_codigo,
            indicador_nome=registro.indicador_nome,
            valor=registro.valor,
            meta=registro.meta,
            status=registro.status,
        )
        for registro in consulta
    ]
