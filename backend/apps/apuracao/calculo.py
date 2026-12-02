"""Cálculo da nota e homologação da competência.

A nota sai dos lançamentos (coleta.interface) e das regras
(normativa.interface). Cargo e tipo de unidade não mudam a conta: vale uma
regra por indicador, a mais geral. O peso vigente já vem da regra — excepcional
se estiver preenchido, inclusive zero; senão, o da portaria.

Três formas:

- proporção da meta: pontos = mínimo(valor / meta, 1) × peso vigente;
- média dos subindicadores: nota = média das notas dos filhos (0 a 100);
  pontos = (nota / 100) × peso vigente;
- nota informada: pontos = (valor / 100) × peso vigente.

A nota do avaliado soma os pontos dos indicadores de primeiro nível. Tudo com
1 casa decimal, meio para cima. Indicador sem valor ou sem meta não entra na
conta: fica como pendência de zerar até o CAM confirmar na homologação.

Unidade e distrito vêm de cadastro.interface. A nota da unidade é a média das
notas dos avaliados da unidade; a do distrito, a média das notas dos avaliados
do distrito. As duas são calculadas na consulta, a partir das notas gravadas.

Homologar a competência publica os resultados. O estado "publicada" fica neste
app: o app publicacao vai precisar ler estes resultados, e chamá-lo daqui
fecharia um ciclo entre os dois.
"""

from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.acesso.interface import usuario_tem_permissao
from apps.auditoria.interface import registrar
from apps.cadastro.interface import vinculos_unidade_pessoa
from apps.coleta.interface import registros_da_competencia
from apps.normativa.interface import CompetenciaNaoCadastrada, regras_para_apuracao

from .models import (
    Ciclo,
    Homologacao,
    ResultadoAvaliado,
    ResultadoIndicador,
    SituacaoApuracao,
    StatusCiclo,
)
from .services import CicloNaoEncontrado

PERMISSAO_HOMOLOGAR = "acesso.homologar_resultado"
PERMISSAO_JULGAR = "acesso.julgar_recurso"

_UM_DECIMO = Decimal("0.1")
_CEM = Decimal("100")
_UM = Decimal("1")
_ZERO = Decimal("0")
_NIVEL_PRIMEIRO = "indicador"
_MEDIA = "media_subindicadores"
_PROPORCAO = "proporcao"
_NOTA_INFORMADA = "nota_informada"


@dataclass(frozen=True)
class IndicadorApurado:
    indicador_id: int
    indicador_codigo: str
    indicador_nome: str
    nivel: str
    forma_calculo: str
    valor: Decimal | None
    meta: Decimal | None
    peso_vigente: Decimal
    nota: Decimal | None
    pontos: Decimal | None
    regra: str
    pendente_zerar: bool
    zerado: bool
    motivo: str


@dataclass(frozen=True)
class ResultadoApurado:
    ano: int
    mes: int
    avaliado_id: str
    avaliado_nome: str
    unidade_id: str
    distrito_id: str
    nota: Decimal
    publicado: bool
    indicadores: tuple[IndicadorApurado, ...]


@dataclass
class _Parcial:
    indicador_id: int
    indicador_codigo: str
    indicador_nome: str
    nivel: str
    forma_calculo: str
    regra: str
    valor: Decimal | None
    meta: Decimal | None
    peso_vigente: Decimal
    nota_precisa: Decimal | None
    nota: Decimal | None
    pontos: Decimal | None
    pendente_zerar: bool
    zerado: bool
    motivo: str
    bloqueado: bool


def calcular(usuario, ano, mes):
    """Calcula a competência encerrada. Não zera pendência: só lista."""
    _exige(usuario, PERMISSAO_HOMOLOGAR)
    ano, mes = _ano_mes(ano, mes)
    with transaction.atomic():
        _ciclo_encerrado(ano, mes)
        homologacao = _travar_homologacao(ano, mes, criar=True)
        if homologacao.situacao == SituacaoApuracao.PUBLICADA:
            raise ValidationError(
                {"situacao": "A competência já está homologada e publicada."}
            )
        quantidade, pendencias = _gravar_competencia(ano, mes, zerar=False)
        agora = timezone.now()
        homologacao.situacao = SituacaoApuracao.CALCULADA
        homologacao.calculada_em = agora
        homologacao.homologada_em = None
        homologacao.publicada_em = None
        homologacao.confirmou_zerados = False
        homologacao.usuario_id = usuario.pk
        homologacao.save()
        _auditar(
            usuario,
            "calcular",
            "apuracao",
            ano,
            mes,
            "",
            f"{quantidade} avaliado(s); {len(pendencias)} pendência(s) de zerar",
        )
    return consultar_resultados(ano, mes)


def homologar(usuario, ano, mes, confirmar_zerados=False, zerados=None):
    """Homologa a competência. Sem a confirmação dos zerados, recusa.

    Quando a homologação conclui, a competência fica publicada. Não há etapa
    separada de publicação.
    """
    _exige(usuario, PERMISSAO_HOMOLOGAR)
    ano, mes = _ano_mes(ano, mes)
    with transaction.atomic():
        _ciclo_encerrado(ano, mes)
        homologacao = _travar_homologacao(ano, mes, criar=False)
        if homologacao is None:
            raise ValidationError({"situacao": "Calcule a competência antes de homologar."})
        if homologacao.situacao == SituacaoApuracao.PUBLICADA:
            raise ValidationError(
                {"situacao": "A competência já está homologada e publicada."}
            )
        pendencias = _listar_pendencias(ano, mes)
        if pendencias and not _confirmou(confirmar_zerados, zerados, pendencias):
            raise ValidationError(
                {
                    "confirmar_zerados": (
                        "Confirme os indicadores que ficarão zerados antes de homologar."
                    )
                }
            )
        if pendencias:
            homologacao.confirmou_zerados = True
            _auditar(
                usuario,
                "confirmar_zerados",
                "homologacao",
                ano,
                mes,
                "pendente",
                _texto_pendencias(pendencias),
            )
        _gravar_competencia(ano, mes, zerar=True)
        agora = timezone.now()
        homologacao.situacao = SituacaoApuracao.PUBLICADA
        homologacao.homologada_em = agora
        homologacao.publicada_em = agora
        homologacao.usuario_id = usuario.pk
        homologacao.save()
        _auditar(
            usuario,
            "homologar_resultado",
            "homologacao",
            ano,
            mes,
            SituacaoApuracao.CALCULADA,
            SituacaoApuracao.PUBLICADA,
        )
    return consultar_resultados(ano, mes)


def recalcular_avaliado(usuario, avaliado_id, ano, mes):
    """Recalcula um avaliado. O recurso deferido usa esta função.

    A competência precisa estar com o ciclo encerrado. Se já foi publicada,
    indicador que continuar sem valor ou sem meta permanece zerado — a
    confirmação do CAM não é desfeita. A nota nova entra na média da unidade
    e na do distrito na próxima consulta.
    """
    if not (
        usuario_tem_permissao(usuario, PERMISSAO_HOMOLOGAR)
        or usuario_tem_permissao(usuario, PERMISSAO_JULGAR)
    ):
        raise PermissionDenied
    ano, mes = _ano_mes(ano, mes)
    avaliado_id = str(avaliado_id)
    with transaction.atomic():
        _ciclo_encerrado(ano, mes)
        homologacao = _travar_homologacao(ano, mes, criar=False)
        publicada = (
            homologacao is not None and homologacao.situacao == SituacaoApuracao.PUBLICADA
        )
        anterior = ResultadoAvaliado.objects.filter(
            ano=ano, mes=mes, avaliado_id=avaliado_id
        ).first()
        nota_anterior = "" if anterior is None else format(anterior.nota, "f")
        _gravar_avaliado(ano, mes, avaliado_id, zerar=publicada)
        novo = ResultadoAvaliado.objects.get(ano=ano, mes=mes, avaliado_id=avaliado_id)
        _auditar(
            usuario,
            "recalcular_avaliado",
            "resultado_avaliado",
            ano,
            mes,
            nota_anterior,
            format(novo.nota, "f"),
            identificador=f"{ano}-{mes:02d}:{avaliado_id}",
        )
    return resultado_do_avaliado(avaliado_id, ano, mes)


def resultados_publicados(ano, mes):
    """Resultados da competência, só depois da publicação. Senão, lista vazia."""
    try:
        ano_i, mes_i = _ano_mes(ano, mes)
    except ValidationError:
        return []
    if not _publicada(ano_i, mes_i):
        return []
    return [
        _resultado_apurado(item, publicado=True)
        for item in _consulta_avaliados(ano_i, mes_i)
    ]


def resultado_do_avaliado(avaliado_id, ano, mes):
    """Resultado de um avaliado, com o detalhe por indicador.

    Devolve None se ainda não há cálculo. O campo ``publicado`` diz se a
    competência já foi homologada. Antes disso a publicação não deve exibir.
    """
    try:
        ano_i, mes_i = _ano_mes(ano, mes)
    except ValidationError:
        return None
    item = (
        ResultadoAvaliado.objects.filter(ano=ano_i, mes=mes_i, avaliado_id=str(avaliado_id))
        .prefetch_related("indicadores")
        .first()
    )
    if item is None:
        return None
    return _resultado_apurado(item, publicado=_publicada(ano_i, mes_i))


def consultar_resultados(ano, mes):
    """Payload da tela de homologação e da API de resultados."""
    ano, mes = _ano_mes(ano, mes)
    situacao, publicada = _situacao(ano, mes)
    avaliados = [
        _avaliado_dict(item) for item in _consulta_avaliados(ano, mes)
    ]
    return {
        "ano": ano,
        "mes": mes,
        "situacao": situacao,
        "publicada": publicada,
        "avaliados": avaliados,
        "pendencias": _listar_pendencias(ano, mes),
    }


def consultar_resumo(ano, mes):
    """Notas de unidade e de distrito. A média usa as notas já gravadas."""
    ano, mes = _ano_mes(ano, mes)
    situacao, publicada = _situacao(ano, mes)
    por_unidade = defaultdict(list)
    por_distrito = defaultdict(list)
    distrito_da_unidade = {}
    for item in ResultadoAvaliado.objects.filter(ano=ano, mes=mes):
        if item.unidade_id:
            por_unidade[item.unidade_id].append(item.nota)
            distrito_da_unidade.setdefault(item.unidade_id, item.distrito_id)
        if item.distrito_id:
            por_distrito[item.distrito_id].append(item.nota)
    unidades = [
        {
            "unidade_id": unidade_id,
            "distrito_id": distrito_da_unidade.get(unidade_id, ""),
            "nota": _texto(arredondar(_media(notas))),
            "quantidade": len(notas),
        }
        for unidade_id, notas in sorted(por_unidade.items())
    ]
    distritos = [
        {
            "distrito_id": distrito_id,
            "nota": _texto(arredondar(_media(notas))),
            "quantidade": len(notas),
        }
        for distrito_id, notas in sorted(por_distrito.items())
    ]
    return {
        "ano": ano,
        "mes": mes,
        "situacao": situacao,
        "publicada": publicada,
        "unidades": unidades,
        "distritos": distritos,
    }


def arredondar(valor):
    """1 casa decimal, arredondando para cima a partir de 0,5."""
    return Decimal(valor).quantize(_UM_DECIMO, rounding=ROUND_HALF_UP)


def _gravar_competencia(ano, mes, zerar):
    registros = registros_da_competencia(ano, mes)
    por_avaliado = defaultdict(list)
    for registro in registros:
        por_avaliado[registro.avaliado_id].append(registro)
    ResultadoAvaliado.objects.filter(ano=ano, mes=mes).delete()
    contexto = _contexto(ano, mes)
    vinculos = _vinculos()
    pendencias = []
    for avaliado_id in sorted(por_avaliado):
        criado = _persistir(
            ano,
            mes,
            avaliado_id,
            por_avaliado[avaliado_id],
            contexto,
            vinculos.get(avaliado_id),
            zerar,
        )
        pendencias.extend(criado)
    return len(por_avaliado), pendencias


def _gravar_avaliado(ano, mes, avaliado_id, zerar):
    registros = [
        registro
        for registro in registros_da_competencia(ano, mes)
        if registro.avaliado_id == avaliado_id
    ]
    if not registros:
        raise ValidationError(
            {"avaliado": "Não há lançamento deste avaliado na competência."}
        )
    ResultadoAvaliado.objects.filter(ano=ano, mes=mes, avaliado_id=avaliado_id).delete()
    _persistir(
        ano,
        mes,
        avaliado_id,
        registros,
        _contexto(ano, mes),
        _vinculos().get(avaliado_id),
        zerar,
    )


def _persistir(ano, mes, avaliado_id, registros, contexto, vinculo, zerar):
    parciais = _calcular_parciais(registros, contexto, zerar)
    if vinculo:
        nome = vinculo["nome"] or ""
        unidade_id = _texto_id(vinculo.get("unidadeId"))
        distrito_id = _texto_id(vinculo.get("distritoId"))
    else:
        primeiro = registros[0]
        nome = primeiro.avaliado_nome
        unidade_id = primeiro.unidade_id or ""
        distrito_id = primeiro.distrito_id or ""
    resultado = ResultadoAvaliado.objects.create(
        ano=ano,
        mes=mes,
        avaliado_id=avaliado_id,
        avaliado_nome=nome,
        unidade_id=unidade_id,
        distrito_id=distrito_id,
        nota=_nota_do_avaliado(parciais),
    )
    ResultadoIndicador.objects.bulk_create(
        [
            ResultadoIndicador(
                resultado=resultado,
                indicador_id=parcial.indicador_id,
                indicador_codigo=parcial.indicador_codigo,
                indicador_nome=parcial.indicador_nome,
                nivel=parcial.nivel,
                forma_calculo=parcial.forma_calculo,
                regra=parcial.regra,
                valor=parcial.valor,
                meta=parcial.meta,
                peso_vigente=parcial.peso_vigente,
                nota=parcial.nota,
                pontos=parcial.pontos,
                pendente_zerar=parcial.pendente_zerar,
                zerado=parcial.zerado,
                motivo=parcial.motivo,
            )
            for parcial in parciais
        ]
    )
    return [
        {
            "avaliado_id": avaliado_id,
            "avaliado_nome": nome,
            "indicador_id": parcial.indicador_id,
            "indicador_codigo": parcial.indicador_codigo,
            "indicador_nome": parcial.indicador_nome,
            "motivo": parcial.motivo,
        }
        for parcial in parciais
        if parcial.pendente_zerar
    ]


def _nota_do_avaliado(parciais):
    total = _ZERO
    for parcial in parciais:
        if parcial.nivel == _NIVEL_PRIMEIRO and parcial.pontos is not None:
            total += parcial.pontos
    return arredondar(total)


def _calcular_parciais(registros, contexto, zerar):
    por_id, por_codigo, filhos = contexto
    por_registro = {}
    for registro in registros:
        por_registro.setdefault(registro.indicador_id, registro)

    ids = set(por_registro)
    fila = list(ids)
    while fila:
        regra = por_id.get(fila.pop())
        if regra is None or not regra.indicador_pai_codigo:
            continue
        pai = por_codigo.get(regra.indicador_pai_codigo)
        if pai is not None and pai.indicador_id not in ids:
            ids.add(pai.indicador_id)
            fila.append(pai.indicador_id)

    mudou = True
    while mudou:
        mudou = False
        for regra in por_id.values():
            if regra.indicador_id in ids or not regra.indicador_pai_codigo:
                continue
            pai = por_codigo.get(regra.indicador_pai_codigo)
            if (
                pai is not None
                and pai.indicador_id in ids
                and pai.forma_calculo == _MEDIA
            ):
                ids.add(regra.indicador_id)
                mudou = True

    memo = {}
    em_curso = set()

    def avaliar(regra):
        if regra.indicador_id in memo:
            return memo[regra.indicador_id]
        if regra.indicador_id in em_curso:
            parcial = _pendencia_de_regra(regra, por_registro.get(regra.indicador_id), "sem_filhos")
        else:
            em_curso.add(regra.indicador_id)
            parcial = _avaliar_regra(regra, por_registro.get(regra.indicador_id), filhos, avaliar)
            em_curso.remove(regra.indicador_id)
        if zerar and parcial.pendente_zerar:
            parcial = _zerar(parcial)
        memo[regra.indicador_id] = parcial
        return parcial

    parciais = []
    for indicador_id in ids:
        regra = por_id.get(indicador_id)
        if regra is None:
            continue
        parciais.append(avaliar(regra))

    for indicador_id, registro in por_registro.items():
        if indicador_id in por_id:
            continue
        parcial = _pendencia_de_registro(registro, "sem_regra")
        if zerar:
            parcial = _zerar(parcial)
        parciais.append(parcial)
    return parciais


def _avaliar_regra(regra, registro, filhos, avaliar):
    if regra.forma_calculo == _MEDIA:
        da_familia = filhos.get(regra.indicador_codigo, [])
        if not da_familia:
            return _pendencia_de_regra(regra, registro, "sem_filhos")
        notas = []
        bloqueado = False
        for filho in da_familia:
            item = avaliar(filho)
            if item.bloqueado or item.nota_precisa is None:
                bloqueado = True
            else:
                notas.append(item.nota_precisa)
        if bloqueado:
            return _bloqueado(regra, registro)
        media = sum(notas, _ZERO) / Decimal(len(notas))
        return _pontuado(regra, registro, media, (media / _CEM) * regra.peso_vigente)

    if regra.forma_calculo == _PROPORCAO:
        return _proporcao(regra, registro)
    if regra.forma_calculo == _NOTA_INFORMADA:
        return _nota_informada(regra, registro)
    return _pendencia_de_regra(regra, registro, "forma_desconhecida")


def _proporcao(regra, registro):
    valor = None if registro is None else registro.valor
    meta = regra.meta
    if valor is None and meta is None:
        motivo = "sem_valor_e_meta"
    elif valor is None:
        motivo = "sem_valor"
    elif meta is None or meta == 0:
        motivo = "sem_meta"
    else:
        razao = valor / meta
        if razao > _UM:
            razao = _UM
        return _pontuado(regra, registro, razao * _CEM, razao * regra.peso_vigente)
    return _pendencia_de_regra(regra, registro, motivo)


def _nota_informada(regra, registro):
    valor = None if registro is None else registro.valor
    if valor is None:
        return _pendencia_de_regra(regra, registro, "sem_valor")
    return _pontuado(regra, registro, valor, (valor / _CEM) * regra.peso_vigente)


def _pontuado(regra, registro, nota_precisa, pontos_precisos):
    return _Parcial(
        indicador_id=regra.indicador_id,
        indicador_codigo=regra.indicador_codigo,
        indicador_nome=regra.indicador_nome,
        nivel=regra.nivel,
        forma_calculo=regra.forma_calculo,
        regra=regra.orientacao_calculo,
        valor=None if registro is None else registro.valor,
        meta=regra.meta,
        peso_vigente=regra.peso_vigente,
        nota_precisa=nota_precisa,
        nota=arredondar(nota_precisa),
        pontos=arredondar(pontos_precisos),
        pendente_zerar=False,
        zerado=False,
        motivo="",
        bloqueado=False,
    )


def _pendencia_de_regra(regra, registro, motivo):
    return _Parcial(
        indicador_id=regra.indicador_id,
        indicador_codigo=regra.indicador_codigo,
        indicador_nome=regra.indicador_nome,
        nivel=regra.nivel,
        forma_calculo=regra.forma_calculo,
        regra=regra.orientacao_calculo,
        valor=None if registro is None else registro.valor,
        meta=regra.meta,
        peso_vigente=regra.peso_vigente,
        nota_precisa=None,
        nota=None,
        pontos=None,
        pendente_zerar=True,
        zerado=False,
        motivo=motivo,
        bloqueado=True,
    )


def _pendencia_de_registro(registro, motivo):
    return _Parcial(
        indicador_id=registro.indicador_id,
        indicador_codigo=registro.indicador_codigo,
        indicador_nome=registro.indicador_nome,
        nivel="",
        forma_calculo="",
        regra="",
        valor=registro.valor,
        meta=registro.meta,
        peso_vigente=_ZERO,
        nota_precisa=None,
        nota=None,
        pontos=None,
        pendente_zerar=True,
        zerado=False,
        motivo=motivo,
        bloqueado=True,
    )


def _bloqueado(regra, registro):
    return _Parcial(
        indicador_id=regra.indicador_id,
        indicador_codigo=regra.indicador_codigo,
        indicador_nome=regra.indicador_nome,
        nivel=regra.nivel,
        forma_calculo=regra.forma_calculo,
        regra=regra.orientacao_calculo,
        valor=None if registro is None else registro.valor,
        meta=regra.meta,
        peso_vigente=regra.peso_vigente,
        nota_precisa=None,
        nota=None,
        pontos=None,
        pendente_zerar=False,
        zerado=False,
        motivo="depende_de_pendencia",
        bloqueado=True,
    )


def _zerar(parcial):
    return _Parcial(
        indicador_id=parcial.indicador_id,
        indicador_codigo=parcial.indicador_codigo,
        indicador_nome=parcial.indicador_nome,
        nivel=parcial.nivel,
        forma_calculo=parcial.forma_calculo,
        regra=parcial.regra,
        valor=parcial.valor,
        meta=parcial.meta,
        peso_vigente=parcial.peso_vigente,
        nota_precisa=_ZERO,
        nota=_ZERO,
        pontos=_ZERO,
        pendente_zerar=False,
        zerado=True,
        motivo=parcial.motivo,
        bloqueado=False,
    )


def _contexto(ano, mes):
    try:
        regras = regras_para_apuracao(ano=ano, mes=mes)
    except CompetenciaNaoCadastrada as exc:
        raise ValidationError({"competencia": str(exc)}) from None
    por_id = {}
    for regra in regras:
        atual = por_id.get(regra.indicador_id)
        if atual is None or _mais_geral(regra, atual):
            por_id[regra.indicador_id] = regra
    por_codigo = {regra.indicador_codigo: regra for regra in por_id.values()}
    filhos = defaultdict(list)
    for regra in por_id.values():
        if regra.indicador_pai_codigo:
            filhos[regra.indicador_pai_codigo].append(regra)
    return por_id, por_codigo, filhos


def _mais_geral(nova, atual):
    """A2: cargo e tipo de unidade não entram. Fica a regra que vale para mais gente."""

    def especificidade(regra):
        return (2 if regra.cargo else 0) + (1 if regra.tipo_unidade else 0)

    nova_esp = especificidade(nova)
    atual_esp = especificidade(atual)
    if nova_esp != atual_esp:
        return nova_esp < atual_esp
    return (nova.cargo, nova.tipo_unidade) < (atual.cargo, atual.tipo_unidade)


def _vinculos():
    return {item["avaliadoId"]: item for item in vinculos_unidade_pessoa()}


def _consulta_avaliados(ano, mes):
    return ResultadoAvaliado.objects.filter(ano=ano, mes=mes).prefetch_related("indicadores")


def _resultado_apurado(item, publicado):
    return ResultadoApurado(
        ano=item.ano,
        mes=item.mes,
        avaliado_id=item.avaliado_id,
        avaliado_nome=item.avaliado_nome,
        unidade_id=item.unidade_id,
        distrito_id=item.distrito_id,
        nota=item.nota,
        publicado=publicado,
        indicadores=tuple(_indicador_apurado(indicador) for indicador in item.indicadores.all()),
    )


def _indicador_apurado(indicador):
    return IndicadorApurado(
        indicador_id=indicador.indicador_id,
        indicador_codigo=indicador.indicador_codigo,
        indicador_nome=indicador.indicador_nome,
        nivel=indicador.nivel,
        forma_calculo=indicador.forma_calculo,
        valor=indicador.valor,
        meta=indicador.meta,
        peso_vigente=indicador.peso_vigente,
        nota=indicador.nota,
        pontos=indicador.pontos,
        regra=indicador.regra,
        pendente_zerar=indicador.pendente_zerar,
        zerado=indicador.zerado,
        motivo=indicador.motivo,
    )


def _avaliado_dict(item):
    return {
        "avaliado_id": item.avaliado_id,
        "avaliado_nome": item.avaliado_nome,
        "unidade_id": item.unidade_id,
        "distrito_id": item.distrito_id,
        "nota": _texto(item.nota),
        "indicadores": [_indicador_dict(indicador) for indicador in item.indicadores.all()],
    }


def _indicador_dict(indicador):
    return {
        "indicador_id": indicador.indicador_id,
        "indicador_codigo": indicador.indicador_codigo,
        "indicador_nome": indicador.indicador_nome,
        "nivel": indicador.nivel,
        "forma_calculo": indicador.forma_calculo,
        "valor": _texto(indicador.valor),
        "meta": _texto(indicador.meta),
        "peso_vigente": _texto(indicador.peso_vigente),
        "nota": _texto(indicador.nota),
        "pontos": _texto(indicador.pontos),
        "regra": indicador.regra,
        "pendente_zerar": indicador.pendente_zerar,
        "zerado": indicador.zerado,
        "motivo": indicador.motivo,
    }


def _listar_pendencias(ano, mes):
    consulta = (
        ResultadoIndicador.objects.filter(
            resultado__ano=ano,
            resultado__mes=mes,
            pendente_zerar=True,
        )
        .select_related("resultado")
        .order_by("resultado__avaliado_id", "indicador_codigo", "id")
    )
    return [
        {
            "avaliado_id": item.resultado.avaliado_id,
            "avaliado_nome": item.resultado.avaliado_nome,
            "indicador_id": item.indicador_id,
            "indicador_codigo": item.indicador_codigo,
            "indicador_nome": item.indicador_nome,
            "motivo": item.motivo,
        }
        for item in consulta
    ]


def _situacao(ano, mes):
    homologacao = Homologacao.objects.filter(ano=ano, mes=mes).first()
    if homologacao is None:
        return "nao_calculada", False
    return homologacao.situacao, homologacao.situacao == SituacaoApuracao.PUBLICADA


def _publicada(ano, mes):
    return Homologacao.objects.filter(
        ano=ano,
        mes=mes,
        situacao=SituacaoApuracao.PUBLICADA,
    ).exists()


def _media(notas):
    return sum(notas, _ZERO) / Decimal(len(notas))


def _texto(valor):
    if valor is None:
        return None
    return format(valor, "f")


def _texto_id(valor):
    if valor in (None, ""):
        return ""
    return str(valor)


def _texto_pendencias(pendencias):
    return "; ".join(
        f"{item['avaliado_id']} {item['indicador_codigo']} ({item['motivo']})"
        for item in pendencias
    )


def _confirmou(flag, zerados, pendencias):
    if flag is True or flag == 1:
        return True
    if isinstance(flag, str) and flag.strip().casefold() in {"1", "true", "sim", "s"}:
        return True
    if not isinstance(zerados, list):
        return False
    esperados = {(item["avaliado_id"], int(item["indicador_id"])) for item in pendencias}
    recebidos = set()
    for item in zerados:
        if not isinstance(item, dict):
            return False
        try:
            recebidos.add((str(item["avaliado_id"]), int(item["indicador_id"])))
        except (KeyError, TypeError, ValueError):
            return False
    return recebidos == esperados


def _ciclo_encerrado(ano, mes):
    try:
        ciclo = Ciclo.objects.select_for_update().get(ano=ano, mes=mes)
    except Ciclo.DoesNotExist:
        raise CicloNaoEncontrado(ano, mes) from None
    if ciclo.status != StatusCiclo.ENCERRADO:
        raise ValidationError({"ciclo": "O ciclo precisa estar encerrado para calcular."})
    return ciclo


def _travar_homologacao(ano, mes, criar):
    atual = Homologacao.objects.select_for_update().filter(ano=ano, mes=mes).first()
    if atual is not None or not criar:
        return atual
    try:
        with transaction.atomic():
            return Homologacao.objects.create(
                ano=ano,
                mes=mes,
                situacao=SituacaoApuracao.CALCULADA,
                calculada_em=timezone.now(),
            )
    except IntegrityError:
        return Homologacao.objects.select_for_update().get(ano=ano, mes=mes)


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


def _auditar(usuario, operacao, entidade, ano, mes, anterior, novo, identificador=""):
    registrar(
        componente="apuracao",
        usuario=usuario,
        operacao=operacao,
        entidade=entidade,
        identificador=identificador or f"{ano}-{mes:02d}",
        valor_anterior=anterior,
        valor_novo=novo,
    )
