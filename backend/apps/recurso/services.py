"""Apresentação e julgamento do recurso.

O avaliado contesta um indicador do próprio resultado, em até 5 dias corridos
da publicação. O CAM/SECOGE julga uma vez: deferido grava o valor corrigido e
recalcula a nota; indeferido não muda o resultado.
"""

from datetime import timedelta

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.acesso.interface import usuario_tem_permissao
from apps.apuracao.interface import data_publicacao, recalcular_avaliado, resultado_do_avaliado
from apps.auditoria.interface import registrar
from apps.cadastro.interface import avaliado_do_request
from apps.coleta.interface import corrigir_valor

from .models import Recurso, StatusRecurso

PERMISSAO_APRESENTAR = "acesso.apresentar_recurso"
PERMISSAO_JULGAR = "acesso.julgar_recurso"
PRAZO_DIAS = 5

_POR_ROTULO = {rotulo.casefold(): codigo for codigo, rotulo in StatusRecurso.choices}


class RecursoNaoEncontrado(LookupError):
    def __init__(self):
        super().__init__("Recurso não encontrado.")


def apresentar(usuario, request, ano, mes, motivo, indicador_id=None, indicador_codigo=None):
    """Abre o recurso do avaliado logado sobre um indicador do resultado dele.

    O avaliado informado no corpo é ignorado: vale a pessoa ligada ao login.
    Fora do prazo, ou com recurso já existente para o mesmo indicador, recusa.
    """
    _exige(usuario, PERMISSAO_APRESENTAR)
    ano, mes = _ano_mes(ano, mes)
    motivo = _texto_obrigatorio(motivo, "motivo", "Informe o motivo do recurso.")
    publicada_em = data_publicacao(ano, mes)
    if publicada_em is None:
        raise ValidationError({"competencia": "A competência ainda não foi publicada."})
    if not _no_prazo(publicada_em):
        raise ValidationError(
            {
                "prazo": (
                    "O prazo de 5 dias corridos a partir da publicação já encerrou. "
                    "Não é possível apresentar recurso."
                )
            }
        )
    pessoa = avaliado_do_request(request)
    if pessoa is None:
        raise ValidationError({"avaliado": "Não há avaliado vinculado a este login."})
    resultado = resultado_do_avaliado(pessoa["id"], ano, mes)
    if resultado is None or not resultado.publicado:
        raise ValidationError({"resultado": "Não há resultado publicado seu nesta competência."})
    indicador = _indicador_do_resultado(resultado, indicador_id, indicador_codigo)
    if Recurso.objects.filter(
        ano=ano,
        mes=mes,
        avaliado_id=pessoa["id"],
        indicador_id=indicador.indicador_id,
    ).exists():
        raise ValidationError(
            {"indicador": "Já existe recurso seu para este indicador nesta competência."}
        )
    recurso = Recurso(
        ano=ano,
        mes=mes,
        avaliado_id=pessoa["id"],
        avaliado_nome=pessoa["nome"] or resultado.avaliado_nome,
        indicador_id=indicador.indicador_id,
        indicador_codigo=indicador.indicador_codigo,
        indicador_nome=indicador.indicador_nome,
        motivo=motivo,
        valor_original=indicador.valor,
        status=StatusRecurso.ABERTO,
        apresentado_por_id=usuario.pk,
    )
    try:
        with transaction.atomic():
            recurso.full_clean()
            recurso.save()
            _auditar(usuario, "apresentar_recurso", recurso, "", motivo)
    except IntegrityError:
        raise ValidationError(
            {"indicador": "Já existe recurso seu para este indicador nesta competência."}
        ) from None
    return recurso


def listar(usuario, request, ano, mes, status=None):
    """Recursos da competência. Quem julga vê todos; o avaliado vê só os seus."""
    ano, mes = _ano_mes(ano, mes)
    codigo = _status(status)
    julga = usuario_tem_permissao(usuario, PERMISSAO_JULGAR)
    apresenta = usuario_tem_permissao(usuario, PERMISSAO_APRESENTAR)
    if not julga and not apresenta:
        raise PermissionDenied
    consulta = Recurso.objects.filter(ano=ano, mes=mes)
    if codigo:
        consulta = consulta.filter(status=codigo)
    if not julga:
        pessoa = avaliado_do_request(request)
        if pessoa is None:
            return []
        consulta = consulta.filter(avaliado_id=pessoa["id"])
    return list(consulta.order_by("-apresentado_em", "-id"))


def julgar(usuario, recurso_id, decisao, justificativa, valor_corrigido=None):
    """Julga uma vez. Deferido corrige o valor e recalcula; indeferido não muda nada."""
    _exige(usuario, PERMISSAO_JULGAR)
    codigo = _decisao(decisao)
    texto = _texto_obrigatorio(
        justificativa,
        "justificativa",
        "Informe a justificativa do julgamento.",
    )
    with transaction.atomic():
        recurso = _obter(recurso_id)
        if recurso.status != StatusRecurso.ABERTO:
            raise ValidationError({"status": "Este recurso já foi julgado."})
        if codigo == StatusRecurso.DEFERIDO:
            recurso.valor_corrigido = corrigir_valor(
                recurso.ano,
                recurso.mes,
                recurso.avaliado_id,
                recurso.indicador_id,
                valor_corrigido,
                usuario=usuario,
            )
            recalcular_avaliado(usuario, recurso.avaliado_id, recurso.ano, recurso.mes)
            novo = f"deferido {format(recurso.valor_corrigido, 'f')}: {texto}"
        else:
            recurso.valor_corrigido = None
            novo = f"indeferido: {texto}"
        anterior = recurso.status
        recurso.status = codigo
        recurso.justificativa = texto
        recurso.julgado_em = timezone.now()
        recurso.julgado_por_id = usuario.pk
        recurso.full_clean()
        recurso.save()
        _auditar(usuario, "julgar_recurso", recurso, anterior, novo)
    return recurso


def _indicador_do_resultado(resultado, indicador_id, indicador_codigo):
    if indicador_id in (None, "") and indicador_codigo in (None, ""):
        raise ValidationError({"indicador": "Informe o indicador do recurso."})
    candidatos = list(resultado.indicadores)
    if indicador_id not in (None, ""):
        try:
            numero = int(indicador_id)
        except (TypeError, ValueError):
            raise ValidationError({"indicador": "Indicador inválido."}) from None
        candidatos = [item for item in candidatos if item.indicador_id == numero]
    if indicador_codigo not in (None, ""):
        codigo = str(indicador_codigo).strip()
        candidatos = [item for item in candidatos if item.indicador_codigo == codigo]
    if len(candidatos) != 1:
        raise ValidationError(
            {"indicador": "Este indicador não faz parte do seu resultado nesta competência."}
        )
    return candidatos[0]


def _no_prazo(publicada_em, agora=None):
    agora = timezone.localtime(agora or timezone.now())
    data_pub = timezone.localtime(publicada_em).date()
    return agora.date() <= data_pub + timedelta(days=PRAZO_DIAS)


def _obter(recurso_id):
    try:
        return Recurso.objects.select_for_update().get(pk=int(recurso_id))
    except (Recurso.DoesNotExist, TypeError, ValueError):
        raise RecursoNaoEncontrado from None


def _exige(usuario, permissao):
    if not usuario_tem_permissao(usuario, permissao):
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


def _status(valor):
    if valor in (None, ""):
        return None
    texto = str(valor).strip()
    if texto in StatusRecurso.values:
        return texto
    codigo = _POR_ROTULO.get(texto.casefold())
    if codigo:
        return codigo
    raise ValidationError({"status": "Status desconhecido."})


def _decisao(valor):
    if valor in (None, ""):
        raise ValidationError({"decisao": "Informe se o recurso foi deferido ou indeferido."})
    texto = str(valor).strip()
    if texto in (StatusRecurso.DEFERIDO, StatusRecurso.INDEFERIDO):
        return texto
    codigo = _POR_ROTULO.get(texto.casefold())
    if codigo in (StatusRecurso.DEFERIDO, StatusRecurso.INDEFERIDO):
        return codigo
    raise ValidationError({"decisao": "A decisão é deferido ou indeferido."})


def _texto_obrigatorio(valor, campo, mensagem):
    if valor is None:
        raise ValidationError({campo: mensagem})
    texto = str(valor).strip()
    if not texto:
        raise ValidationError({campo: mensagem})
    if len(texto) > 4000:
        raise ValidationError({campo: "O texto pode ter no máximo 4000 caracteres."})
    return texto


def _auditar(usuario, operacao, recurso, anterior, novo):
    registrar(
        usuario=usuario,
        componente="recurso",
        operacao=operacao,
        entidade="recurso",
        identificador=str(recurso.pk),
        valor_anterior=anterior,
        valor_novo=novo,
    )
