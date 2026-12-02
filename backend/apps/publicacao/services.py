"""Consulta da própria pontuação e exportação dos resultados publicados.

Não grava apuração. Lê a competência publicada e o resultado pela interface da
apuração, e o recorte territorial pela interface do cadastro.
"""

import csv
import io
from decimal import Decimal, ROUND_HALF_UP

from django.core.exceptions import PermissionDenied, ValidationError

from apps.acesso.interface import usuario_tem_permissao
from apps.apuracao.interface import (
    competencias_publicadas,
    resultado_do_avaliado,
    resultados_publicados,
)
from apps.auditoria.interface import registrar
from apps.cadastro.interface import Escopo, avaliado_do_request, escopo_do_request

PERMISSAO_CONSULTAR = "acesso.consultar_propria_pontuacao"
PERMISSAO_REGISTRAR = "acesso.registrar_resultado"
PERMISSAO_HOMOLOGAR = "acesso.homologar_resultado"
PERMISSAO_PUBLICAR = "acesso.publicar_resultado"
PERMISSOES_EXPORTAR = (
    PERMISSAO_REGISTRAR,
    PERMISSAO_HOMOLOGAR,
    PERMISSAO_PUBLICAR,
)

_UM_DECIMO = Decimal("0.1")
_MESES = (
    "",
    "Janeiro",
    "Fevereiro",
    "Março",
    "Abril",
    "Maio",
    "Junho",
    "Julho",
    "Agosto",
    "Setembro",
    "Outubro",
    "Novembro",
    "Dezembro",
)
COLUNAS_CSV = (
    "avaliado",
    "unidade",
    "distrito",
    "indicador",
    "valor",
    "meta",
    "pontos",
    "nota final",
)


class CompetenciaNaoPublicada(Exception):
    def __init__(self):
        super().__init__("A competência ainda não foi publicada.")


class AvaliadoNaoVinculado(Exception):
    def __init__(self):
        super().__init__("Não há avaliado vinculado a este login.")


class ResultadoIndisponivel(Exception):
    def __init__(self):
        super().__init__("Não há resultado publicado para você nesta competência.")


def pode_exportar(usuario):
    """CAM/SECOGE (homologa ou publica) e Técnico (lança) exportam o CSV."""
    return any(usuario_tem_permissao(usuario, permissao) for permissao in PERMISSOES_EXPORTAR)


def listar_competencias():
    """Competências publicadas, da mais recente para a mais antiga."""
    return [
        {
            "ano": item["ano"],
            "mes": item["mes"],
            "label": f"{_MESES[item['mes']]}/{item['ano']}",
            "publicada_em": item["publicada_em"],
        }
        for item in competencias_publicadas()
    ]


def minha_pontuacao(request, ano, mes):
    """Nota do avaliado logado, o detalhe dos indicadores e as duas médias.

    Não devolve o resultado individual de outra pessoa. Competência que ainda
    não foi publicada não entra, mesmo que o cálculo já exista.
    """
    ano, mes = _ano_mes(ano, mes)
    if not _publicada(ano, mes):
        raise CompetenciaNaoPublicada
    pessoa = avaliado_do_request(request)
    if pessoa is None:
        raise AvaliadoNaoVinculado
    resultado = resultado_do_avaliado(pessoa["id"], ano, mes)
    if resultado is None or not resultado.publicado:
        raise ResultadoIndisponivel
    publicados = resultados_publicados(ano, mes)
    return {
        "ano": ano,
        "mes": mes,
        "avaliado_id": resultado.avaliado_id,
        "avaliado_nome": resultado.avaliado_nome,
        "nota": _numero(resultado.nota),
        "unidade_id": resultado.unidade_id,
        "distrito_id": resultado.distrito_id,
        "nota_unidade": _numero(_media_de(publicados, "unidade_id", resultado.unidade_id)),
        "nota_distrito": _numero(_media_de(publicados, "distrito_id", resultado.distrito_id)),
        "indicadores": [
            _indicador(item)
            for item in sorted(
                resultado.indicadores,
                key=lambda item: (item.indicador_codigo, item.indicador_id),
            )
        ],
    }


def exportar_csv(usuario, request, ano, mes):
    """CSV da competência publicada, no escopo de quem pediu.

    CAM/SECOGE vê o município. O Técnico fica no escopo cadastrado (unidade,
    distrito ou município). Devolve o texto UTF-8 e o nome do arquivo.
    """
    if not pode_exportar(usuario):
        raise PermissionDenied
    ano, mes = _ano_mes(ano, mes)
    if not _publicada(ano, mes):
        raise CompetenciaNaoPublicada
    visivel = _filtro_de_escopo(usuario, request)
    publicados = [item for item in resultados_publicados(ano, mes) if visivel(item)]
    unidades, distritos = _nomes()
    linhas = _linhas(publicados, unidades, distritos)
    registrar(
        usuario=usuario,
        componente="publicacao",
        operacao="exportar_csv",
        entidade="resultado",
        identificador=f"{ano}-{mes:02d}",
        valor_anterior="",
        valor_novo=f"{len(linhas)} linha(s)",
    )
    return _csv(linhas), f"resultados-{ano}-{mes:02d}.csv"


def _indicador(item):
    return {
        "indicador_codigo": item.indicador_codigo,
        "indicador_nome": item.indicador_nome,
        "forma_calculo": item.forma_calculo,
        "regra": item.regra,
        "valor": _numero(item.valor),
        "meta": _numero(item.meta),
        "peso": _numero(item.peso_vigente),
        "pontos": _numero(item.pontos),
    }


def _filtro_de_escopo(usuario, request):
    """CAM/SECOGE enxerga o município. O Técnico usa o escopo do cadastro."""
    if usuario_tem_permissao(usuario, PERMISSAO_HOMOLOGAR) or usuario_tem_permissao(
        usuario, PERMISSAO_PUBLICAR
    ):
        return lambda resultado: True
    escopo = escopo_do_request(request)
    if escopo.municipal:
        return lambda resultado: True
    if escopo.unidade_id:
        unidade_id = str(escopo.unidade_id)
        return lambda resultado: resultado.unidade_id == unidade_id
    if escopo.distrito_id:
        distrito_id = str(escopo.distrito_id)
        return lambda resultado: resultado.distrito_id == distrito_id
    return lambda resultado: False


def _nomes():
    escopo = Escopo(municipal=True)
    unidades = {item.pk: item.nome for item in escopo.unidades()}
    distritos = {item.pk: item.nome for item in escopo.distritos()}
    return unidades, distritos


def _linhas(resultados, unidades, distritos):
    linhas = []
    for resultado in sorted(resultados, key=lambda item: (item.avaliado_nome, item.avaliado_id)):
        indicadores = sorted(
            resultado.indicadores,
            key=lambda item: (item.indicador_codigo, item.indicador_id),
        )
        if not indicadores:
            linhas.append(_linha(resultado, None, unidades, distritos))
            continue
        for indicador in indicadores:
            linhas.append(_linha(resultado, indicador, unidades, distritos))
    return linhas


def _linha(resultado, indicador, unidades, distritos):
    if indicador is None:
        indicador_nome = valor = meta = pontos = ""
    else:
        indicador_nome = indicador.indicador_nome
        valor = _texto(indicador.valor)
        meta = _texto(indicador.meta)
        pontos = _texto(indicador.pontos)
    return [
        resultado.avaliado_nome,
        _nome(unidades, resultado.unidade_id),
        _nome(distritos, resultado.distrito_id),
        indicador_nome,
        valor,
        meta,
        pontos,
        _texto(resultado.nota),
    ]


def _csv(linhas):
    buffer = io.StringIO(newline="")
    escritor = csv.writer(buffer, delimiter=";", lineterminator="\n")
    escritor.writerow(COLUNAS_CSV)
    escritor.writerows(linhas)
    return buffer.getvalue()


def _media_de(resultados, campo, identificador):
    """Média das notas já publicadas da unidade ou do distrito, 1 casa, meio para cima."""
    if not identificador:
        return None
    notas = [item.nota for item in resultados if getattr(item, campo) == identificador]
    if not notas:
        return None
    return _arredondar(sum(notas, Decimal("0")) / Decimal(len(notas)))


def _arredondar(valor):
    return Decimal(valor).quantize(_UM_DECIMO, rounding=ROUND_HALF_UP)


def _publicada(ano, mes):
    return any(item["ano"] == ano and item["mes"] == mes for item in competencias_publicadas())


def _numero(valor):
    if valor is None:
        return None
    return format(valor, "f")


def _texto(valor):
    if valor is None:
        return ""
    return format(valor, "f")


def _nome(mapa, identificador):
    if not identificador:
        return ""
    return mapa.get(identificador, identificador)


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
