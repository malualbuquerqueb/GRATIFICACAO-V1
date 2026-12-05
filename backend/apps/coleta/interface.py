"""Contrato da coleta com a apuração e com o recurso.

A apuração importa só este módulo para ler o que foi lançado. O recurso
deferido grava o valor corrigido por ``corrigir_valor`` e depois pede o
recálculo à apuração. Este arquivo não importa a apuração: quem precisa saber
se o ciclo está aberto é o services, via apps.apuracao.interface.
"""

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

from django.core.exceptions import ValidationError
from django.db import transaction

from .models import HistoricoRegistro, RegistroIndicador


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


def corrigir_valor(ano, mes, avaliado_id, indicador_id, valor, usuario=None):
    """Grava o valor corrigido de um lançamento já enviado.

    O ciclo da competência está encerrado: o técnico não altera mais o
    registro. Quem chama é o julgamento deferido do recurso, que em seguida
    recalcula a nota. Devolve o valor gravado, com duas casas decimais.
    """
    try:
        ano_i = int(ano)
        mes_i = int(mes)
        indicador = int(indicador_id)
    except (TypeError, ValueError):
        raise ValidationError({"valor_corrigido": "Não foi possível localizar o lançamento."}) from None
    numero = _decimal_corrigido(valor)
    with transaction.atomic():
        try:
            registro = RegistroIndicador.objects.select_for_update().get(
                ano=ano_i,
                mes=mes_i,
                avaliado_id=str(avaliado_id),
                indicador_id=indicador,
            )
        except RegistroIndicador.DoesNotExist:
            raise ValidationError(
                {"valor_corrigido": "Não há lançamento deste indicador para corrigir."}
            ) from None
        anterior = registro.valor
        registro.valor = numero
        registro.full_clean()
        registro.save(update_fields=["valor", "atualizado_em"])
        usuario_id, usuario_nome = _autor(usuario)
        HistoricoRegistro.objects.create(
            registro=registro,
            usuario_id=usuario_id,
            usuario_nome=usuario_nome,
            valor_anterior="" if anterior is None else format(anterior, "f"),
            novo_valor=format(numero, "f"),
            motivo="Valor corrigido no julgamento do recurso",
        )
    return numero


def _decimal_corrigido(valor):
    if valor is None or (isinstance(valor, str) and not valor.strip()):
        raise ValidationError({"valor_corrigido": "Informe o valor corrigido."})
    try:
        numero = valor if isinstance(valor, Decimal) else Decimal(str(valor).strip())
    except (InvalidOperation, ValueError):
        raise ValidationError({"valor_corrigido": "Informe um número."}) from None
    if numero < 0:
        raise ValidationError({"valor_corrigido": "O valor corrigido não pode ser negativo."})
    return numero.quantize(Decimal("0.01"))


def _autor(usuario):
    if usuario is None or getattr(usuario, "pk", None) is None:
        return None, ""
    nome = (usuario.get_full_name() or "").strip()
    return usuario.pk, nome or usuario.get_username()
