"""Abertura e encerramento do ciclo de avaliação.

As duas operações exigem a permissão já existente acesso.encerrar_ciclo
(papel CAM/SECOGE). A competência é conferida em normativa.interface: sem
competência cadastrada o ciclo não abre. Não há prazo de fechamento nem
bloqueio por lançamento pendente — isso ainda não está decidido. Um ciclo
encerrado não é reaberto.
"""

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction
from django.db.models import Count
from django.utils import timezone

from apps.acesso.interface import usuario_tem_permissao
from apps.auditoria.interface import registrar
from apps.normativa.interface import competencia_cadastrada

from .models import Ciclo, StatusCiclo

PERMISSAO_ENCERRAR_CICLO = "acesso.encerrar_ciclo"


class CicloNaoEncontrado(LookupError):
    """Não há ciclo para o mês pedido."""

    def __init__(self, ano, mes):
        self.ano = ano
        self.mes = mes
        super().__init__(f"Não há ciclo para {mes:02d}/{ano}.")


def abrir_ciclo(usuario, ano, mes):
    """Abre o ciclo da competência. Falha se ela não existir ou se o ciclo já existir."""
    _exige(usuario)
    ano, mes = _ano_mes(ano, mes)
    if not competencia_cadastrada(ano, mes):
        raise ValidationError(
            {"competencia": f"Não há competência cadastrada para {mes:02d}/{ano}."}
        )
    with transaction.atomic():
        if Ciclo.objects.filter(ano=ano, mes=mes).exists():
            raise ValidationError({"competencia": "Já existe ciclo para essa competência."})
        ciclo = Ciclo(ano=ano, mes=mes, status=StatusCiclo.ABERTO)
        ciclo.full_clean()
        try:
            with transaction.atomic():
                ciclo.save()
        except IntegrityError:
            raise ValidationError({"competencia": "Já existe ciclo para essa competência."}) from None
        _auditar(usuario, "abrir_ciclo", ano, mes, "", StatusCiclo.ABERTO)
        return ciclo


def encerrar_ciclo(usuario, ano, mes):
    """Encerra o ciclo aberto. Não reabre e não exige lançamentos concluídos."""
    _exige(usuario)
    ano, mes = _ano_mes(ano, mes)
    with transaction.atomic():
        try:
            ciclo = Ciclo.objects.select_for_update().get(ano=ano, mes=mes)
        except Ciclo.DoesNotExist:
            raise CicloNaoEncontrado(ano, mes) from None
        if ciclo.status != StatusCiclo.ABERTO:
            raise ValidationError({"status": "O ciclo desta competência já está encerrado."})
        ciclo.status = StatusCiclo.ENCERRADO
        ciclo.encerrado_em = timezone.now()
        ciclo.full_clean()
        ciclo.save(update_fields=["status", "encerrado_em"])
        _auditar(usuario, "encerrar_ciclo", ano, mes, StatusCiclo.ABERTO, StatusCiclo.ENCERRADO)
        return ciclo


def progresso_por_status():
    """Quantos ciclos estão em cada status. A lista da API usa este resumo."""
    contagem = {valor: 0 for valor, _rotulo in StatusCiclo.choices}
    for linha in Ciclo.objects.values("status").annotate(total=Count("id")):
        contagem[linha["status"]] = linha["total"]
    return contagem


def _exige(usuario):
    if not usuario_tem_permissao(usuario, PERMISSAO_ENCERRAR_CICLO):
        raise PermissionDenied


def _ano_mes(ano, mes):
    try:
        ano_i = int(ano)
        mes_i = int(mes)
    except (TypeError, ValueError):
        raise ValidationError({"competencia": "Ano e mês precisam ser números."}) from None
    if ano_i < 2000 or ano_i > 2100:
        raise ValidationError({"ano": "Informe um ano entre 2000 e 2100."})
    if mes_i < 1 or mes_i > 12:
        raise ValidationError({"mes": "O mês fica entre 1 e 12."})
    return ano_i, mes_i


def _auditar(usuario, operacao, ano, mes, anterior, novo):
    registrar(
        componente="apuracao",
        usuario=usuario,
        operacao=operacao,
        entidade="ciclo",
        identificador=f"{ano}-{mes:02d}",
        valor_anterior=anterior,
        valor_novo=novo,
    )
