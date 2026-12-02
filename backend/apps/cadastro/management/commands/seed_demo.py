"""Dados fictícios para demonstrar o fluxo da gratificação.

Idempotente: rodar de novo não duplica usuário, cadastro, normativa nem lançamento.
``--reset`` apaga e recria só o que este comando reconhece como demonstração.

A senha vem de ``SGGD_DEMO_PASSWORD`` e não fica no código. E-mails usam o
domínio de documentação ``example.test``.

O Técnico só tem escopo de distrito se a pessoa ligada ao login for
coordenadora (``cadastro/escopo.py``). Essa pessoa também entra no cálculo,
porque o cadastro trata coordenador como avaliado. Os coordenadores do grupo
Avaliado são outras pessoas.
"""

import os
from contextlib import contextmanager
from datetime import date
from decimal import Decimal
from types import SimpleNamespace

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import IntegrityError, transaction
from django.db.models import ProtectedError, Q

from apps.apuracao.calculo import calcular, homologar
from apps.apuracao.models import (
    Ciclo,
    Homologacao,
    ResultadoAvaliado,
    ResultadoIndicador,
    StatusCiclo,
)
from apps.apuracao.services import abrir_ciclo, encerrar_ciclo
from apps.auditoria.models import RegistroAuditoria
from apps.cadastro.models import Avaliado, Distrito, PerfilId, Unidade
from apps.cadastro.services import Autor, salvar
from apps.coleta.models import RegistroIndicador, StatusRegistro
from apps.coleta.services import enviar, listar, salvar_rascunho
from apps.normativa.models import Competencia, Indicador, Normativa, RegraCalculo
from apps.normativa.services import (
    cadastrar_competencia,
    cadastrar_indicador,
    cadastrar_normativa,
    configurar_regra,
)

CODIGO_NORMATIVA = "DEMO-FICTICIA"
AUTOR_SEED = "seed_demo"
OBSERVACAO = "Lançamento fictício de demonstração."
ABRANGENCIA = "Cenário fictício, para qualquer cargo e tipo de unidade."

DISTRITOS = (
    {"chave": "aurora", "nome": "Distrito Fictício Aurora"},
    {"chave": "boreal", "nome": "Distrito Fictício Boreal"},
)

UNIDADES = (
    {
        "chave": "aurora-leste",
        "nome": "USF Fictícia Aurora Leste",
        "distrito": "aurora",
        "tipo": "USF",
        "cnes": "9901001",
    },
    {
        "chave": "aurora-oeste",
        "nome": "UBT Fictícia Aurora Oeste",
        "distrito": "aurora",
        "tipo": "UBT",
        "cnes": "9901002",
    },
    {
        "chave": "aurora-centro",
        "nome": "USF Fictícia Aurora Centro",
        "distrito": "aurora",
        "tipo": "USF",
        "cnes": "9901003",
    },
    {
        "chave": "boreal-norte",
        "nome": "USF Fictícia Boreal Norte",
        "distrito": "boreal",
        "tipo": "USF",
        "cnes": "9902001",
    },
    {
        "chave": "boreal-sul",
        "nome": "UBT Fictícia Boreal Sul",
        "distrito": "boreal",
        "tipo": "UBT",
        "cnes": "9902002",
    },
    {
        "chave": "boreal-serra",
        "nome": "USF Fictícia Boreal Serra",
        "distrito": "boreal",
        "tipo": "USF",
        "cnes": "9902003",
    },
)

OPERADORES = (
    {
        "username": "cam",
        "grupo": "CAM/SECOGE",
        "nome": "Camila Fictícia",
        "perfil": PerfilId.SEAB,
    },
    {
        "username": "configurador",
        "grupo": "Configurador",
        "nome": "Dora Fictícia",
        "perfil": PerfilId.CONFIGURADOR,
    },
)

TECNICOS = (
    {
        "username": "tecnico_norte",
        "grupo": "Técnico",
        "nome": "Téo Fictício",
        "distrito": "aurora",
        "matricula": "DEMO-9001",
    },
    {
        "username": "tecnico_sul",
        "grupo": "Técnico",
        "nome": "Tália Fictícia",
        "distrito": "boreal",
        "matricula": "DEMO-9002",
    },
)

# lancamento_b: o que fica na competência aberta (mês atual).
AVALIADOS = (
    {
        "username": "helena",
        "nome": "Helena Viana Fictícia",
        "matricula": "DEMO-1001",
        "perfil": PerfilId.GESTOR,
        "unidade": "aurora-leste",
        "lancamento_b": "enviar",
    },
    {
        "username": "otavio",
        "nome": "Otávio Leme Fictício",
        "matricula": "DEMO-1002",
        "perfil": PerfilId.GESTOR,
        "unidade": "aurora-oeste",
        "lancamento_b": "rascunho",
    },
    {
        "username": "livia",
        "nome": "Lívia Prado Fictícia",
        "matricula": "DEMO-1003",
        "perfil": PerfilId.GESTOR,
        "unidade": "aurora-centro",
        "lancamento_b": "vazio",
    },
    {
        "username": "caio",
        "nome": "Caio Mendonça Fictício",
        "matricula": "DEMO-1004",
        "perfil": PerfilId.COORDENADOR,
        "distrito": "aurora",
        "lancamento_b": "vazio",
    },
    {
        "username": "nara",
        "nome": "Nara Queiroz Fictícia",
        "matricula": "DEMO-1005",
        "perfil": PerfilId.GESTOR,
        "unidade": "boreal-norte",
        "lancamento_b": "enviar",
    },
    {
        "username": "pedro",
        "nome": "Pedro Salazar Fictício",
        "matricula": "DEMO-1006",
        "perfil": PerfilId.GESTOR,
        "unidade": "boreal-sul",
        "lancamento_b": "rascunho",
    },
    {
        "username": "rita",
        "nome": "Rita Dourado Fictícia",
        "matricula": "DEMO-1007",
        "perfil": PerfilId.GESTOR,
        "unidade": "boreal-serra",
        "lancamento_b": "vazio",
    },
    {
        "username": "davi",
        "nome": "Davi Nunes Fictício",
        "matricula": "DEMO-1008",
        "perfil": PerfilId.COORDENADOR,
        "distrito": "boreal",
        "lancamento_b": "vazio",
    },
)

INDICADORES = (
    {
        "codigo": "DEMO-1",
        "nome": "Relatórios mensais fictícios",
        "forma_calculo": "proporcao",
        "nivel": "indicador",
        "unidade_medida": "relatórios",
        "formula": "Relatórios entregues no mês, em cenário fictício.",
        "peso_portaria": "20",
        "meta": "6",
        "valor": "5",
    },
    {
        "codigo": "DEMO-2",
        "nome": "Qualidade assistencial fictícia",
        "forma_calculo": "media_subindicadores",
        "nivel": "indicador",
        "unidade_medida": "nota",
        "formula": "Média fictícia de dois subindicadores.",
        "peso_portaria": "30",
        "peso_excepcional": "25",
        "valor": "1",
    },
    {
        "codigo": "DEMO-2.1",
        "nome": "Visitas domiciliares fictícias",
        "forma_calculo": "proporcao",
        "nivel": "subindicador",
        "codigo_pai": "DEMO-2",
        "unidade_medida": "visitas",
        "formula": "Visitas realizadas sobre a meta, em cenário fictício.",
        "peso_portaria": "10",
        "meta": "10",
        "valor": "8",
    },
    {
        "codigo": "DEMO-2.2",
        "nome": "Satisfação fictícia da equipe",
        "forma_calculo": "nota_informada",
        "nivel": "subindicador",
        "codigo_pai": "DEMO-2",
        "unidade_medida": "nota",
        "formula": "Nota de 0 a 100 informada pelo técnico, em cenário fictício.",
        "peso_portaria": "10",
        "valor": "60",
    },
    {
        "codigo": "DEMO-3",
        "nome": "Educação permanente fictícia",
        "forma_calculo": "nota_informada",
        "nivel": "indicador",
        "unidade_medida": "nota",
        "formula": "Atingimento de 0 a 100, em cenário fictício.",
        "peso_portaria": "15",
        "valor": "80",
    },
    {
        "codigo": "DEMO-4",
        "nome": "Produção sem meta fictícia",
        "forma_calculo": "proporcao",
        "nivel": "indicador",
        "unidade_medida": "produção",
        "formula": "Proporção sem meta cadastrada, para o alerta de zerados.",
        "peso_portaria": "10",
        "valor": "4",
    },
)

VALORES = {item["codigo"]: Decimal(item["valor"]) for item in INDICADORES}
NOMES_DISTRITOS = {item["nome"] for item in DISTRITOS}
NOMES_UNIDADES = {item["nome"]: item["cnes"] for item in UNIDADES}
CNES = {item["cnes"] for item in UNIDADES}
MATRICULAS = {item["matricula"] for item in AVALIADOS} | {item["matricula"] for item in TECNICOS}
USERNAMES = (
    [item["username"] for item in OPERADORES]
    + [item["username"] for item in TECNICOS]
    + [item["username"] for item in AVALIADOS]
)


def meses_demonstracao(hoje=None):
    """Mês anterior (competência publicada) e mês atual (ciclo aberto)."""
    hoje = hoje or date.today()
    if hoje.month == 1:
        anterior = (hoje.year - 1, 12)
    else:
        anterior = (hoje.year, hoje.month - 1)
    return anterior, (hoje.year, hoje.month)


def _email(username):
    return f"{username}@example.test"


def _email_escopo(username):
    return f"escopo.{username}@example.test"


def _emails_demo():
    emails = [_email(username) for username in USERNAMES]
    emails.extend(_email_escopo(item["username"]) for item in TECNICOS)
    return emails


def _partes_nome(nome):
    partes = nome.split(" ", 1)
    if len(partes) == 1:
        return partes[0], ""
    return partes[0], partes[1]


def _request(usuario):
    return SimpleNamespace(user=usuario, auth=None)


def _autor():
    return Autor(nome=AUTOR_SEED, perfil="Configurador")


def _senha():
    senha = os.environ.get("SGGD_DEMO_PASSWORD", "")
    if not senha.strip():
        raise CommandError(
            "Defina a variável de ambiente SGGD_DEMO_PASSWORD com a senha dos "
            "usuários de demonstração. A senha não fica no código."
        )
    return senha


def _grupo(nome):
    try:
        return Group.objects.get(name=nome)
    except Group.DoesNotExist:
        raise CommandError(
            f"O papel {nome} não existe. Rode as migrações do acesso antes do seed."
        ) from None


@contextmanager
def _service(nome):
    try:
        yield
    except CommandError:
        raise
    except (ValidationError, PermissionDenied, LookupError, IntegrityError) as exc:
        raise CommandError(f"O service {nome} falhou ({type(exc).__name__}): {exc}") from exc


def _publicada(ano, mes):
    return Homologacao.objects.filter(
        ano=ano,
        mes=mes,
        situacao="publicada",
    ).exists()


def _preflight(ano_a, mes_a, ano_b, mes_b):
    demo = Normativa.objects.filter(codigo=CODIGO_NORMATIVA).first()
    for ano, mes in ((ano_a, mes_a), (ano_b, mes_b)):
        competencia = (
            Competencia.objects.filter(ano=ano, mes=mes).select_related("normativa").first()
        )
        if competencia and (demo is None or competencia.normativa_id != demo.id):
            raise CommandError(
                "O service cadastrar_competencia não pode seguir: "
                f"{mes:02d}/{ano} já está na normativa {competencia.normativa.codigo}, "
                "que não é de demonstração."
            )
        ciclo = Ciclo.objects.filter(ano=ano, mes=mes).first()
        if ciclo and (competencia is None or demo is None or competencia.normativa_id != demo.id):
            raise CommandError(
                "O service abrir_ciclo não pode seguir: já existe ciclo em "
                f"{mes:02d}/{ano} que não é de demonstração."
            )


def _exigir_mes_so_de_demo(ano, mes, ids_demo):
    if (
        RegistroIndicador.objects.filter(ano=ano, mes=mes)
        .exclude(avaliado_id__in=ids_demo)
        .exists()
        or ResultadoAvaliado.objects.filter(ano=ano, mes=mes)
        .exclude(avaliado_id__in=ids_demo)
        .exists()
    ):
        raise CommandError(
            f"Há dados que não são de demonstração em {mes:02d}/{ano}. "
            "O service homologar publica a competência inteira, então o seed não segue."
        )


class Command(BaseCommand):
    help = (
        "Cria dados fictícios de demonstração (usuários, cadastro, normativa e "
        "duas competências), usando os services do fluxo. Idempotente. "
        "--reset apaga e recria só esses dados. Exige SGGD_DEMO_PASSWORD."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--reset",
            action="store_true",
            help="Apaga e recria só os dados de demonstração.",
        )

    def handle(self, *args, **options):
        senha = _senha()
        (ano_a, mes_a), (ano_b, mes_b) = meses_demonstracao()
        with transaction.atomic():
            _preflight(ano_a, mes_a, ano_b, mes_b)
            if options["reset"]:
                _reset()
            usuarios = _garantir_usuarios(senha)
            _garantir_territorio(usuarios)
            _garantir_normativa(usuarios["configurador"], ano_a, mes_a, ano_b, mes_b)
            ids_demo = set(
                Avaliado.objects.filter(matricula__in=MATRICULAS).values_list("pk", flat=True)
            )
            _exigir_mes_so_de_demo(ano_a, mes_a, ids_demo)
            _exigir_mes_so_de_demo(ano_b, mes_b, ids_demo)
            tecnicos = [usuarios[item["username"]] for item in TECNICOS]
            _fluxo_publicado(usuarios["cam"], tecnicos, ano_a, mes_a, ids_demo)
            _fluxo_aberto(usuarios["cam"], tecnicos, ano_b, mes_b)
        if int(options.get("verbosity", 1)) >= 1:
            self._resumo(ano_a, mes_a, ano_b, mes_b)

    def _resumo(self, ano_a, mes_a, ano_b, mes_b):
        self.stdout.write("Dados fictícios de demonstração")
        self.stdout.write("Senha: variável de ambiente SGGD_DEMO_PASSWORD (não é exibida).")
        distritos = Distrito.objects.filter(nome__in=NOMES_DISTRITOS).count()
        unidades = Unidade.objects.filter(cnes__in=CNES).count()
        pessoas = Avaliado.objects.filter(matricula__in=MATRICULAS).count()
        self.stdout.write(f"Cadastro: {distritos} distritos, {unidades} unidades, {pessoas} avaliados.")
        self.stdout.write("")
        self.stdout.write("Usuários")
        self.stdout.write(
            "O Técnico enxerga o distrito da pessoa coordenadora ligada ao login. "
            "Essa pessoa também entra no cálculo."
        )
        for username in USERNAMES:
            self.stdout.write(_linha_usuario(username))
        self.stdout.write("")
        self._resumo_normativa()
        self.stdout.write("")
        self._resumo_competencia(ano_a, mes_a, "mês anterior")
        self.stdout.write("")
        self._resumo_competencia(ano_b, mes_b, "mês atual")
        self.stdout.write(self.style.SUCCESS("Demonstração pronta."))

    def _resumo_normativa(self):
        normativa = Normativa.objects.get(codigo=CODIGO_NORMATIVA)
        self.stdout.write(
            f"Normativa {normativa.codigo} — {normativa.nome} ({normativa.get_situacao_display()})"
        )
        indicadores = Indicador.objects.filter(normativa=normativa).select_related("pai")
        for indicador in indicadores:
            regra = indicador.regras.first()
            peso = f"peso {regra.peso_portaria}"
            if regra.peso_excepcional is not None:
                peso += f", peso excepcional {regra.peso_excepcional}"
            meta = "sem meta" if regra.meta is None else f"meta {regra.meta}"
            recuo = "  " if indicador.pai_id else ""
            self.stdout.write(
                f"{recuo}- {indicador.codigo} {indicador.nome} — "
                f"{indicador.get_forma_calculo_display()} — {peso} — {meta}"
            )

    def _resumo_competencia(self, ano, mes, rotulo):
        self.stdout.write(f"Competência {mes:02d}/{ano} ({rotulo})")
        ciclo = Ciclo.objects.filter(ano=ano, mes=mes).first()
        estado = ciclo.get_status_display() if ciclo else "inexistente"
        self.stdout.write(f"  ciclo: {estado}")
        homologacao = Homologacao.objects.filter(ano=ano, mes=mes).first()
        if homologacao:
            self.stdout.write(f"  apuração: {homologacao.get_situacao_display()}")
        registros = RegistroIndicador.objects.filter(ano=ano, mes=mes)
        enviados = registros.filter(status=StatusRegistro.ENVIADO).count()
        rascunhos = registros.filter(status=StatusRegistro.RASCUNHO)
        com_valor = rascunhos.filter(valor__isnull=False).count()
        sem_valor = rascunhos.filter(valor__isnull=True).count()
        self.stdout.write(
            f"  lançamentos: {enviados} enviado(s), "
            f"{com_valor} rascunho(s) com valor, {sem_valor} rascunho(s) sem valor"
        )
        resultados = ResultadoAvaliado.objects.filter(ano=ano, mes=mes).count()
        if resultados:
            self.stdout.write(f"  resultados de avaliados: {resultados}")
        vistos = []
        consulta = ResultadoIndicador.objects.filter(
            resultado__ano=ano,
            resultado__mes=mes,
            zerado=True,
        ).order_by("indicador_codigo")
        for codigo, motivo in consulta.values_list("indicador_codigo", "motivo"):
            par = (codigo, motivo)
            if par not in vistos:
                vistos.append(par)
        for codigo, motivo in vistos:
            self.stdout.write(f"  zerado: {codigo} ({motivo})")


def _linha_usuario(username):
    usuario = get_user_model().objects.get(username=username)
    papel = ", ".join(usuario.groups.order_by("name").values_list("name", flat=True))
    pessoa = Avaliado.objects.filter(usuario=usuario).select_related("unidade", "distrito").first()
    nome = pessoa.nome if pessoa else (usuario.get_full_name() or username)
    extra = ""
    if pessoa and pessoa.unidade_id:
        extra = f" — {pessoa.unidade.nome}"
    elif pessoa and pessoa.distrito_id:
        extra = f" — {pessoa.distrito.nome}"
    if pessoa and pessoa.matricula:
        extra += f" — matrícula {pessoa.matricula}"
    if pessoa and papel == "Técnico" and pessoa.perfil == PerfilId.COORDENADOR:
        extra += " — escopo de distrito"
    return f"  {username} ({papel}) — {nome}{extra}"


def _garantir_usuarios(senha):
    usuarios = {}
    for item in (*OPERADORES, *TECNICOS):
        usuarios[item["username"]] = _garantir_usuario(
            item["username"],
            item["grupo"],
            item["nome"],
            senha,
        )
    for item in AVALIADOS:
        usuarios[item["username"]] = _garantir_usuario(
            item["username"],
            "Avaliado",
            item["nome"],
            senha,
        )
    return usuarios


def _garantir_usuario(username, grupo_nome, nome, senha):
    Usuario = get_user_model()
    usuario = Usuario.objects.filter(username=username).first()
    primeiro, resto = _partes_nome(nome)
    if usuario is None:
        try:
            usuario = Usuario.objects.create_user(
                username,
                email=_email(username),
                password=senha,
                first_name=primeiro,
                last_name=resto,
            )
        except ValidationError as exc:
            raise CommandError(
                f"SGGD_DEMO_PASSWORD foi recusada ao criar o usuário {username}: {exc}"
            ) from exc
    else:
        atuais = set(usuario.groups.values_list("name", flat=True))
        if atuais - {grupo_nome}:
            raise CommandError(
                f"O usuário {username} já tem outro papel "
                f"({', '.join(sorted(atuais))}) e não será alterado."
            )
        if not usuario.check_password(senha):
            try:
                usuario.set_password(senha)
                usuario.save(update_fields=["password"])
            except ValidationError as exc:
                raise CommandError(
                    f"SGGD_DEMO_PASSWORD foi recusada ao atualizar o usuário {username}: {exc}"
                ) from exc
    grupo = _grupo(grupo_nome)
    if not usuario.groups.filter(pk=grupo.pk).exists():
        usuario.groups.add(grupo)
    return usuario


def _garantir_territorio(usuarios):
    autor = _autor()
    distritos = {}
    for item in DISTRITOS:
        distrito = Distrito.objects.filter(nome=item["nome"]).first()
        if distrito is None:
            with _service("cadastro.salvar"):
                distrito = salvar(Distrito(nome=item["nome"]), autor)
        distritos[item["chave"]] = distrito

    unidades = {}
    for item in UNIDADES:
        distrito = distritos[item["distrito"]]
        unidade = Unidade.objects.filter(cnes=item["cnes"]).first()
        if unidade is None:
            with _service("cadastro.salvar"):
                unidade = salvar(
                    Unidade(
                        nome=item["nome"],
                        distrito=distrito,
                        tipo=item["tipo"],
                        cnes=item["cnes"],
                    ),
                    autor,
                )
        elif unidade.nome != item["nome"] or unidade.distrito_id != distrito.id:
            raise CommandError(
                f"O CNES {item['cnes']} já está na unidade {unidade.nome}, "
                "que não é de demonstração."
            )
        unidades[item["chave"]] = unidade

    for item in OPERADORES:
        _garantir_pessoa(
            nome=item["nome"],
            email=_email(item["username"]),
            perfil=item["perfil"],
            usuario=usuarios[item["username"]],
            matricula="",
            unidade=None,
            distrito=None,
            autor=autor,
        )
    for item in TECNICOS:
        _garantir_pessoa(
            nome=f"{item['nome']} (escopo de demonstração)",
            email=_email_escopo(item["username"]),
            perfil=PerfilId.COORDENADOR,
            usuario=usuarios[item["username"]],
            matricula=item["matricula"],
            unidade=None,
            distrito=distritos[item["distrito"]],
            autor=autor,
        )
    for item in AVALIADOS:
        unidade = unidades.get(item.get("unidade", ""))
        distrito = distritos.get(item.get("distrito", ""))
        if item["perfil"] == PerfilId.GESTOR:
            distrito = None
        _garantir_pessoa(
            nome=item["nome"],
            email=_email(item["username"]),
            perfil=item["perfil"],
            usuario=usuarios[item["username"]],
            matricula=item["matricula"],
            unidade=unidade,
            distrito=distrito,
            autor=autor,
        )


def _garantir_pessoa(nome, email, perfil, usuario, matricula, unidade, distrito, autor):
    pessoa = Avaliado.objects.filter(email=email).first()
    if pessoa is None:
        with _service("cadastro.salvar"):
            return salvar(
                Avaliado(
                    nome=nome,
                    email=email,
                    matricula=matricula or None,
                    perfil=perfil,
                    unidade=unidade,
                    distrito=distrito,
                    usuario=usuario,
                ),
                autor,
            )
    if pessoa.matricula != (matricula or None) or pessoa.usuario_id not in (None, usuario.pk):
        raise CommandError(
            f"O e-mail {email} já está em {pessoa.nome}, que não é de demonstração."
        )
    if pessoa.usuario_id is None:
        pessoa.usuario = usuario
        with _service("cadastro.salvar"):
            salvar(pessoa, autor)
    return pessoa


def _garantir_normativa(configurador, ano_a, mes_a, ano_b, mes_b):
    normativa = Normativa.objects.filter(codigo=CODIGO_NORMATIVA).first()
    if normativa is None:
        with _service("cadastrar_normativa"):
            normativa = cadastrar_normativa(
                configurador,
                {
                    "codigo": CODIGO_NORMATIVA,
                    "nome": "Normativa fictícia de demonstração",
                    "referencia_portaria": "Documento fictício. Não é portaria da SESAU.",
                    "vigencia_inicio": date(ano_a, mes_a, 1),
                    "situacao": "vigente",
                },
            )
    if Competencia.objects.filter(normativa=normativa).exists():
        if _normativa_incompleta(normativa):
            raise CommandError(
                "A normativa de demonstração está incompleta e já vinculada a competência. "
                "Os services cadastrar_indicador e configurar_regra não alteram normativa "
                "vinculada. Use --reset."
            )
    else:
        _criar_indicadores(configurador, normativa)
    for ano, mes in ((ano_a, mes_a), (ano_b, mes_b)):
        if Competencia.objects.filter(ano=ano, mes=mes, normativa=normativa).exists():
            continue
        with _service("cadastrar_competencia"):
            cadastrar_competencia(
                configurador,
                {"normativa": normativa.id, "ano": ano, "mes": mes},
            )
    return normativa


def _normativa_incompleta(normativa):
    for item in INDICADORES:
        indicador = Indicador.objects.filter(normativa=normativa, codigo=item["codigo"]).first()
        if indicador is None:
            return True
        if not RegraCalculo.objects.filter(indicador=indicador, cargo="", tipo_unidade="").exists():
            return True
    return False


def _criar_indicadores(configurador, normativa):
    for item in INDICADORES:
        dados = {
            "normativa": normativa.id,
            "codigo": item["codigo"],
            "nome": item["nome"],
            "forma_calculo": item["forma_calculo"],
            "nivel": item["nivel"],
            "unidade_medida": item["unidade_medida"],
            "formula": item["formula"],
        }
        if item["nivel"] != "indicador":
            dados["codigo_pai"] = item["codigo_pai"]
        with _service("cadastrar_indicador"):
            indicador = cadastrar_indicador(configurador, dados)
        regra = {
            "indicador": indicador.id,
            "peso_portaria": item["peso_portaria"],
            "abrangencia": ABRANGENCIA,
        }
        if "peso_excepcional" in item:
            regra["peso_excepcional"] = item["peso_excepcional"]
        if "meta" in item:
            regra["meta"] = item["meta"]
        with _service("configurar_regra"):
            configurar_regra(configurador, regra)


def _fluxo_publicado(cam, tecnicos, ano, mes, ids_demo):
    if _publicada(ano, mes):
        return
    ciclo = Ciclo.objects.filter(ano=ano, mes=mes).first()
    if ciclo is None or ciclo.status == StatusCiclo.ABERTO:
        if ciclo is None:
            with _service("abrir_ciclo"):
                abrir_ciclo(cam, ano, mes)
        _preencher(tecnicos, ano, mes, ids_demo)
        _enviar(tecnicos, ano, mes, ids_demo)
        with _service("encerrar_ciclo"):
            encerrar_ciclo(cam, ano, mes)
    with _service("calcular"):
        calcular(cam, ano, mes)
    with _service("homologar"):
        homologar(cam, ano, mes, confirmar_zerados=True)


def _fluxo_aberto(cam, tecnicos, ano, mes):
    ciclo = Ciclo.objects.filter(ano=ano, mes=mes).first()
    if ciclo is None:
        with _service("abrir_ciclo"):
            abrir_ciclo(cam, ano, mes)
    elif ciclo.status != StatusCiclo.ABERTO:
        raise CommandError(
            f"O service abrir_ciclo não pode seguir: o ciclo de {mes:02d}/{ano} "
            "já está encerrado e não é reaberto."
        )
    ids_enviar = _ids_por_lancamento("enviar")
    ids_rascunho = _ids_por_lancamento("rascunho")
    _preencher(tecnicos, ano, mes, ids_enviar | ids_rascunho)
    _enviar(tecnicos, ano, mes, ids_enviar)


def _ids_por_lancamento(modo):
    emails = [_email(item["username"]) for item in AVALIADOS if item["lancamento_b"] == modo]
    return set(Avaliado.objects.filter(email__in=emails).values_list("pk", flat=True))


def _preencher(tecnicos, ano, mes, ids_alvo):
    if not ids_alvo:
        return
    vistos = set()
    for tecnico in tecnicos:
        pedido = _request(tecnico)
        with _service("listar"):
            registros = listar(pedido, ano, mes)
        for registro in registros:
            if registro.avaliado_id not in ids_alvo:
                continue
            vistos.add(registro.avaliado_id)
            if registro.status != StatusRegistro.RASCUNHO:
                continue
            if registro.indicador_codigo not in VALORES:
                raise CommandError(
                    "Não há valor de demonstração para o indicador "
                    f"{registro.indicador_codigo}."
                )
            valor = VALORES[registro.indicador_codigo]
            if registro.valor == valor:
                continue
            with _service("salvar_rascunho"):
                salvar_rascunho(tecnico, pedido, registro.id, valor, OBSERVACAO)
    faltando = set(ids_alvo) - vistos
    if faltando:
        raise CommandError(
            "O service listar não gerou lançamento para os avaliados "
            f"{', '.join(sorted(faltando))}. O escopo do técnico não alcança essas pessoas."
        )


def _enviar(tecnicos, ano, mes, ids_alvo):
    for tecnico in tecnicos:
        pedido = _request(tecnico)
        with _service("listar"):
            registros = listar(pedido, ano, mes)
        ids = [
            registro.id
            for registro in registros
            if registro.avaliado_id in ids_alvo and registro.status == StatusRegistro.RASCUNHO
        ]
        if not ids:
            continue
        with _service("enviar"):
            enviar(tecnico, pedido, ano, mes, ids=ids)


def _reset():
    """Apaga só o que este comando marca como demonstração.

    A ordem respeita as chaves PROTECT: auditoria e avaliado seguram unidade
    e distrito; regra e filho seguram indicador; competência segura normativa.
    """
    emails = set(_emails_demo())
    pessoas = Avaliado.objects.filter(Q(email__in=emails) | Q(matricula__in=MATRICULAS))
    for pessoa in pessoas:
        if pessoa.email not in emails:
            raise CommandError(
                f"A matrícula {pessoa.matricula} pertence a {pessoa.email}, "
                "que não é de demonstração. O reset não segue."
            )
    ids_pessoas = list(pessoas.values_list("pk", flat=True))
    unidades = list(Unidade.objects.filter(cnes__in=CNES))
    for unidade in unidades:
        if NOMES_UNIDADES.get(unidade.nome) != unidade.cnes:
            raise CommandError(
                f"O CNES {unidade.cnes} está na unidade {unidade.nome}, "
                "que não é de demonstração. O reset não segue."
            )
    ids_unidades = [unidade.pk for unidade in unidades]
    if Avaliado.objects.filter(unidade_id__in=ids_unidades).exclude(pk__in=ids_pessoas).exists():
        raise CommandError(
            "Há avaliado que não é de demonstração em unidade de demonstração. "
            "O reset não segue."
        )
    distritos = list(Distrito.objects.filter(nome__in=NOMES_DISTRITOS))
    ids_distritos = [distrito.pk for distrito in distritos]
    if (
        Unidade.objects.filter(distrito_id__in=ids_distritos).exclude(pk__in=ids_unidades).exists()
        or Avaliado.objects.filter(distrito_id__in=ids_distritos).exclude(pk__in=ids_pessoas).exists()
    ):
        raise CommandError(
            "Há cadastro que não é de demonstração em distrito de demonstração. "
            "O reset não segue."
        )

    RegistroIndicador.objects.filter(avaliado_id__in=ids_pessoas).delete()
    ResultadoAvaliado.objects.filter(avaliado_id__in=ids_pessoas).delete()

    normativa = Normativa.objects.filter(codigo=CODIGO_NORMATIVA).first()
    if normativa is not None:
        for competencia in Competencia.objects.filter(normativa=normativa):
            restos = RegistroIndicador.objects.filter(
                ano=competencia.ano,
                mes=competencia.mes,
            ).exists() or ResultadoAvaliado.objects.filter(
                ano=competencia.ano,
                mes=competencia.mes,
            ).exists()
            if restos:
                raise CommandError(
                    f"A competência {competencia.mes:02d}/{competencia.ano} ainda tem dados "
                    "que não são de demonstração. O reset não apaga o ciclo."
                )
            Homologacao.objects.filter(ano=competencia.ano, mes=competencia.mes).delete()
            Ciclo.objects.filter(ano=competencia.ano, mes=competencia.mes).delete()
        RegraCalculo.objects.filter(indicador__normativa=normativa).delete()
        Indicador.objects.filter(normativa=normativa).exclude(pai=None).delete()
        Indicador.objects.filter(normativa=normativa).delete()
        Competencia.objects.filter(normativa=normativa).delete()
        normativa.delete()

    usuarios = list(get_user_model().objects.filter(username__in=USERNAMES))
    ids_usuarios = [usuario.pk for usuario in usuarios]
    if Avaliado.objects.filter(usuario_id__in=ids_usuarios).exclude(pk__in=ids_pessoas).exists():
        raise CommandError(
            "Um usuário de demonstração está ligado a um avaliado que não é de demonstração. "
            "O reset não segue."
        )
    RegistroAuditoria.objects.filter(
        Q(usuario_id__in=ids_usuarios)
        | Q(usuario_identificacao=AUTOR_SEED)
        | Q(unidade_id__in=ids_unidades)
        | Q(distrito_id__in=ids_distritos)
    ).delete()
    try:
        pessoas.delete()
        Unidade.objects.filter(pk__in=ids_unidades).delete()
        Distrito.objects.filter(pk__in=ids_distritos).delete()
        get_user_model().objects.filter(pk__in=ids_usuarios).delete()
    except ProtectedError as exc:
        raise CommandError(
            "O reset não apagou um dado de demonstração porque outro registro ainda o usa: "
            f"{exc}"
        ) from exc
