"""Lançamento do resultado pelo Técnico, por avaliado e indicador.

Só quem tem acesso.registrar_resultado grava e envia, e só para os avaliados
ativos do seu escopo (cadastro.interface). O ciclo precisa estar aberto
(apuracao.interface). O estado vai de rascunho para enviado. Não há validação
nem devolução: depois do envio, a correção fica para o recurso.
"""

from decimal import Decimal, InvalidOperation

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction

from apps.acesso.interface import usuario_tem_permissao
from apps.apuracao.interface import ciclo_aberto
from apps.auditoria.interface import registrar
from apps.cadastro.interface import escopo_do_request, vinculos_unidade_pessoa
from apps.normativa.interface import CompetenciaNaoCadastrada, indicadores_para_coleta

from .models import HistoricoRegistro, RegistroIndicador, StatusRegistro

PERMISSAO_REGISTRAR = "acesso.registrar_resultado"

ROTULOS = {
    StatusRegistro.RASCUNHO: "Rascunho",
    StatusRegistro.ENVIADO: "Enviado",
}
_POR_ROTULO = {rotulo.casefold(): codigo for codigo, rotulo in ROTULOS.items()}


class RegistroNaoEncontrado(LookupError):
    def __init__(self):
        super().__init__("Registro não encontrado.")


def listar(request, ano, mes, status=None, avaliado=None):
    """Lista os registros do escopo e gera os que faltam, se o ciclo está aberto."""
    ano, mes = _ano_mes(ano, mes)
    codigo = _status(status)
    vinculos = _vinculos(request)
    ids = _ids(vinculos)
    if ciclo_aberto(ano, mes):
        garantir_registros(ano, mes, vinculos)
    if avaliado and avaliado not in ids:
        return []
    consulta = RegistroIndicador.objects.filter(ano=ano, mes=mes, avaliado_id__in=ids)
    if avaliado:
        consulta = consulta.filter(avaliado_id=avaliado)
    if codigo:
        consulta = consulta.filter(status=codigo)
    return list(consulta.prefetch_related("historico").order_by("avaliado_id", "indicador_codigo", "id"))


def garantir_registros(ano, mes, pessoas):
    """Cria um rascunho por avaliado ativo e indicador de indicadores_para_coleta."""
    if not pessoas:
        return
    try:
        indicadores = indicadores_para_coleta(ano=ano, mes=mes)
    except CompetenciaNaoCadastrada:
        return
    for pessoa in pessoas:
        for indicador in indicadores:
            _criar_se_nao_existe(ano, mes, pessoa, indicador)


def salvar_rascunho(usuario, request, registro_id, valor, observacoes=None):
    """Grava o valor de um rascunho. Registro enviado não é alterado."""
    _exige(usuario, PERMISSAO_REGISTRAR)
    with transaction.atomic():
        registro = _obter(registro_id)
        _exige_no_escopo(request, registro.avaliado_id)
        _exige_ciclo(registro)
        if registro.status != StatusRegistro.RASCUNHO:
            raise ValidationError({"status": "Não é possível alterar um registro enviado."})
        anterior = _texto_valor(registro.valor)
        registro.valor = _decimal(valor, "valor")
        if observacoes is not None:
            registro.observacoes = str(observacoes).strip()
        registro.responsavel_id = usuario.pk
        registro.responsavel_nome = _nome(usuario)
        registro.full_clean()
        registro.save()
        _historico(registro, usuario, anterior, _texto_valor(registro.valor), "Valor informado pelo técnico")
        _auditar(usuario, "salvar_rascunho", registro, anterior, _texto_valor(registro.valor))
        return registro


def enviar(usuario, request, ano, mes, ids=None, avaliado_id=None):
    """Envia em lote os rascunhos com valor da competência, ou uma seleção."""
    _exige(usuario, PERMISSAO_REGISTRAR)
    ano, mes = _ano_mes(ano, mes)
    if not ciclo_aberto(ano, mes):
        raise ValidationError({"ciclo": "O ciclo desta competência não está aberto."})
    vinculos = _vinculos(request)
    ids_pessoas = _ids(vinculos)
    with transaction.atomic():
        garantir_registros(ano, mes, vinculos)
        base = RegistroIndicador.objects.select_for_update().filter(
            ano=ano,
            mes=mes,
            avaliado_id__in=ids_pessoas,
        )
        if avaliado_id:
            if avaliado_id not in ids_pessoas:
                raise RegistroNaoEncontrado
            base = base.filter(avaliado_id=avaliado_id)
        if ids is None:
            alvos = list(base.filter(status=StatusRegistro.RASCUNHO, valor__isnull=False))
            if not alvos:
                raise ValidationError({"ids": "Não há registro com valor para enviar."})
        else:
            alvos = _selecionados(base, ids)
        for registro in alvos:
            anterior = registro.status
            registro.status = StatusRegistro.ENVIADO
            registro.responsavel_id = usuario.pk
            registro.responsavel_nome = _nome(usuario)
            registro.full_clean()
            registro.save()
            _historico(
                registro,
                usuario,
                ROTULOS[anterior],
                ROTULOS[StatusRegistro.ENVIADO],
                "Enviado pelo técnico",
            )
            _auditar(usuario, "enviar_registro", registro, anterior, registro.status)
        salvos = [registro.id for registro in alvos]
    return list(
        RegistroIndicador.objects.filter(pk__in=salvos)
        .prefetch_related("historico")
        .order_by("avaliado_id", "indicador_codigo", "id")
    )


def _vinculos(request):
    return vinculos_unidade_pessoa(escopo=escopo_do_request(request))


def _ids(vinculos):
    return [pessoa["avaliadoId"] for pessoa in vinculos]


def _criar_se_nao_existe(ano, mes, pessoa, indicador):
    if RegistroIndicador.objects.filter(
        ano=ano,
        mes=mes,
        avaliado_id=pessoa["avaliadoId"],
        indicador_id=indicador.indicador_id,
    ).exists():
        return
    registro = RegistroIndicador(
        ano=ano,
        mes=mes,
        avaliado_id=pessoa["avaliadoId"],
        avaliado_nome=pessoa["nome"],
        unidade_id=pessoa["unidadeId"] or "",
        distrito_id=pessoa["distritoId"] or "",
        indicador_id=indicador.indicador_id,
        indicador_codigo=indicador.codigo,
        indicador_nome=indicador.nome,
        meta=indicador.meta,
        status=StatusRegistro.RASCUNHO,
    )
    try:
        registro.full_clean()
        with transaction.atomic():
            registro.save()
    except IntegrityError:
        return
    except ValidationError:
        if RegistroIndicador.objects.filter(
            ano=ano,
            mes=mes,
            avaliado_id=pessoa["avaliadoId"],
            indicador_id=indicador.indicador_id,
        ).exists():
            return
        raise


def _selecionados(base, ids):
    if not isinstance(ids, list) or not ids:
        raise ValidationError({"ids": "Informe os registros a enviar."})
    desejados = []
    for item in ids:
        try:
            numero = int(item)
        except (TypeError, ValueError):
            raise RegistroNaoEncontrado from None
        if numero not in desejados:
            desejados.append(numero)
    encontrados = list(base.filter(pk__in=desejados))
    if {registro.pk for registro in encontrados} != set(desejados):
        raise RegistroNaoEncontrado
    for registro in encontrados:
        if registro.status != StatusRegistro.RASCUNHO:
            raise ValidationError({"status": "Não é possível enviar um registro enviado."})
        if registro.valor is None:
            raise ValidationError({"valor": "Informe o valor antes de enviar."})
    return encontrados


def _obter(registro_id):
    try:
        return RegistroIndicador.objects.select_for_update().get(pk=registro_id)
    except (RegistroIndicador.DoesNotExist, ValueError, TypeError):
        raise RegistroNaoEncontrado from None


def _exige(usuario, permissao):
    if not usuario_tem_permissao(usuario, permissao):
        raise PermissionDenied


def _exige_ciclo(registro):
    if not ciclo_aberto(registro.ano, registro.mes):
        raise ValidationError({"ciclo": "O ciclo desta competência não está aberto."})


def _exige_no_escopo(request, avaliado_id):
    if avaliado_id not in _ids(_vinculos(request)):
        raise RegistroNaoEncontrado


def _ano_mes(ano, mes):
    try:
        ano_i = int(ano)
        mes_i = int(mes)
    except (TypeError, ValueError):
        raise ValidationError({"competencia": "Informe ano e mês."}) from None
    if mes_i < 1 or mes_i > 12:
        raise ValidationError({"mes": "O mês fica entre 1 e 12."})
    return ano_i, mes_i


def _status(valor):
    if valor in (None, ""):
        return None
    texto = str(valor).strip()
    if texto in StatusRegistro.values:
        return texto
    codigo = _POR_ROTULO.get(texto.casefold())
    if codigo:
        return codigo
    raise ValidationError({"status": "Status desconhecido."})


def _decimal(valor, campo):
    if valor is None or valor == "":
        raise ValidationError({campo: "Informe o valor."})
    try:
        numero = Decimal(str(valor))
    except (InvalidOperation, ValueError):
        raise ValidationError({campo: "Informe um número."}) from None
    if numero < 0:
        raise ValidationError({campo: "O valor não pode ser negativo."})
    return numero.quantize(Decimal("0.01"))


def _texto_valor(valor):
    if valor is None:
        return "—"
    return format(valor, "f")


def _nome(usuario):
    nome = (usuario.get_full_name() or "").strip()
    return nome or usuario.get_username()


def _historico(registro, usuario, anterior, novo, motivo):
    HistoricoRegistro.objects.create(
        registro=registro,
        usuario_id=getattr(usuario, "pk", None),
        usuario_nome=_nome(usuario),
        valor_anterior=anterior,
        novo_valor=novo,
        motivo=motivo,
    )


def _auditar(usuario, operacao, registro, anterior, novo):
    registrar(
        usuario=usuario,
        componente="coleta",
        operacao=operacao,
        entidade="registro_indicador",
        identificador=str(registro.pk),
        valor_anterior=str(anterior),
        valor_novo=str(novo),
        unidade_id=registro.unidade_id or None,
        distrito_id=registro.distrito_id or None,
    )
