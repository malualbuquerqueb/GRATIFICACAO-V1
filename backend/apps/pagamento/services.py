"""Geração do CSV da remessa e o histórico do que já foi baixado.

Não há API com a folha. Quem tem recurso em aberto fica de fora. A remessa
gravada não é reescrita.
"""

import csv
import io

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction

from apps.acesso.interface import usuario_tem_permissao
from apps.apuracao.interface import data_publicacao, resultados_publicados
from apps.auditoria.interface import registrar
from apps.cadastro.interface import Escopo
from apps.recurso.interface import avaliados_com_recurso_aberto

from .models import Remessa

PERMISSAO_ENVIAR = "acesso.enviar_resultado_folha"
COLUNAS = ("competencia", "matricula", "nome", "cnes", "unidade", "pontuacao")


def gerar(usuario, ano, mes):
    """Monta o CSV da competência publicada e registra a remessa.

    Devolve o texto UTF-8 e o nome do arquivo. Avaliado com recurso aberto
    não entra na linha, mas entra na conta de quem ficou de fora.
    """
    _exige(usuario, PERMISSAO_ENVIAR)
    ano, mes = _ano_mes(ano, mes)
    if data_publicacao(ano, mes) is None:
        raise ValidationError({"competencia": "A competência ainda não foi publicada."})
    abertos = set(avaliados_com_recurso_aberto(ano, mes))
    publicados = sorted(
        resultados_publicados(ano, mes),
        key=lambda item: (item.avaliado_nome.casefold(), item.avaliado_id),
    )
    incluidos = [item for item in publicados if item.avaliado_id not in abertos]
    fora = [item for item in publicados if item.avaliado_id in abertos]
    pessoas, unidades = _cadastro()
    linhas = [_linha(item, pessoas, unidades, ano, mes) for item in incluidos]
    nome = f"remessa-{ano}-{mes:02d}.csv"
    with transaction.atomic():
        remessa = Remessa(
            ano=ano,
            mes=mes,
            usuario_id=usuario.pk,
            usuario_nome=_nome(usuario),
            quantidade_linhas=len(linhas),
            quantidade_fora=len(fora),
            arquivo=nome,
        )
        remessa.full_clean()
        remessa.save()
        registrar(
            usuario=usuario,
            componente="pagamento",
            operacao="gerar_remessa",
            entidade="remessa",
            identificador=f"{ano}-{mes:02d}",
            valor_anterior="",
            valor_novo=f"{len(linhas)} linha(s); {len(fora)} fora",
        )
    return _csv(linhas), nome


def listar(usuario, ano, mes):
    """Histórico das remessas da competência, da mais recente para a mais antiga."""
    _exige(usuario, PERMISSAO_ENVIAR)
    ano, mes = _ano_mes(ano, mes)
    return list(Remessa.objects.filter(ano=ano, mes=mes).order_by("-gerada_em", "-id"))


def _linha(resultado, pessoas, unidades, ano, mes):
    pessoa = pessoas.get(resultado.avaliado_id)
    unidade = unidades.get(resultado.unidade_id)
    matricula = "" if pessoa is None or not pessoa.matricula else pessoa.matricula
    cnes = "" if unidade is None or not unidade.cnes else unidade.cnes
    nome_unidade = unidade.nome if unidade is not None else (resultado.unidade_id or "")
    return [
        f"{ano}-{mes:02d}",
        matricula,
        resultado.avaliado_nome,
        cnes,
        nome_unidade,
        format(resultado.nota, "f"),
    ]


def _cadastro():
    escopo = Escopo(municipal=True)
    pessoas = {pessoa.pk: pessoa for pessoa in escopo.avaliados()}
    unidades = {unidade.pk: unidade for unidade in escopo.unidades()}
    return pessoas, unidades


def _csv(linhas):
    buffer = io.StringIO(newline="")
    escritor = csv.writer(buffer, delimiter=";", lineterminator="\n")
    escritor.writerow(COLUNAS)
    escritor.writerows(linhas)
    return buffer.getvalue()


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


def _nome(usuario):
    nome = (usuario.get_full_name() or "").strip()
    return nome or usuario.get_username()
