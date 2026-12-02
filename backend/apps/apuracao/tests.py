from decimal import Decimal

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.exceptions import PermissionDenied, ValidationError
from django.test import TestCase
from rest_framework.test import APIClient

from apps.auditoria.interface import consultar
from apps.cadastro.models import Avaliado, Distrito, Unidade
from apps.coleta.models import RegistroIndicador
from apps.normativa import services as normativa

from . import calculo, services
from .interface import ciclo_aberto, recalcular_avaliado, resultado_do_avaliado, resultados_publicados
from .models import Ciclo, Homologacao, ResultadoAvaliado, ResultadoIndicador, SituacaoApuracao, StatusCiclo

SENHA = "Senha-de-teste-123"


def _pessoa(username, papel=None):
    usuario = get_user_model().objects.create_user(username, password=SENHA)
    if papel:
        usuario.groups.add(Group.objects.get(name=papel))
    return usuario


class CicloServiceTests(TestCase):
    def setUp(self):
        self.configurador = _pessoa("diana", "Configurador")
        self.cam = _pessoa("camila", "CAM/SECOGE")
        self.tecnico = _pessoa("ana", "Técnico")
        self.normativa = normativa.cadastrar_normativa(
            self.configurador,
            {
                "codigo": "CAM-1.2",
                "nome": "Critérios de avaliação e monitoramento 1.2",
                "vigencia_inicio": "2026-01-01",
            },
        )
        normativa.cadastrar_competencia(
            self.configurador,
            {"normativa": self.normativa.id, "ano": 2026, "mes": 9},
        )

    def test_abrir_ciclo_grava_status_e_auditoria(self):
        ciclo = services.abrir_ciclo(self.cam, 2026, 9)

        self.assertEqual(ciclo.status, StatusCiclo.ABERTO)
        self.assertIsNotNone(ciclo.aberto_em)
        self.assertIsNone(ciclo.encerrado_em)
        self.assertTrue(ciclo_aberto(2026, 9))
        rastro = consultar(entidade="ciclo", identificador="2026-09")
        self.assertEqual(len(rastro), 1)
        self.assertEqual(rastro[0].operacao, "abrir_ciclo")
        self.assertEqual(rastro[0].usuario_identificacao, "camila")
        self.assertEqual(rastro[0].valor_anterior, "")
        self.assertEqual(rastro[0].novo_valor, "aberto")

    def test_sem_permissao_nao_abre_nem_encerra(self):
        services.abrir_ciclo(self.cam, 2026, 9)

        for usuario in (self.tecnico, self.configurador):
            with self.subTest(usuario=usuario.username, operacao="abrir"):
                with self.assertRaises(PermissionDenied):
                    services.abrir_ciclo(usuario, 2026, 8)
            with self.subTest(usuario=usuario.username, operacao="encerrar"):
                with self.assertRaises(PermissionDenied):
                    services.encerrar_ciclo(usuario, 2026, 9)

        self.assertEqual(Ciclo.objects.get(ano=2026, mes=9).status, StatusCiclo.ABERTO)

    def test_abrir_exige_competencia_na_normativa(self):
        with self.assertRaises(ValidationError) as bloco:
            services.abrir_ciclo(self.cam, 2026, 8)

        self.assertIn("competência cadastrada", str(bloco.exception))
        self.assertFalse(Ciclo.objects.filter(ano=2026, mes=8).exists())
        self.assertFalse(ciclo_aberto(2026, 8))

    def test_nao_abre_de_novo_nem_reabre_encerrado(self):
        services.abrir_ciclo(self.cam, 2026, 9)
        services.encerrar_ciclo(self.cam, 2026, 9)

        with self.assertRaises(ValidationError) as bloco:
            services.abrir_ciclo(self.cam, 2026, 9)

        self.assertIn("Já existe ciclo", str(bloco.exception))
        self.assertFalse(ciclo_aberto(2026, 9))

    def test_encerrar_grava_data_e_auditoria(self):
        services.abrir_ciclo(self.cam, 2026, 9)

        ciclo = services.encerrar_ciclo(self.cam, "2026", "09")

        self.assertEqual(ciclo.status, StatusCiclo.ENCERRADO)
        self.assertIsNotNone(ciclo.encerrado_em)
        self.assertFalse(ciclo_aberto(2026, 9))
        rastro = consultar(entidade="ciclo", identificador="2026-09")
        self.assertEqual([item.operacao for item in rastro], ["abrir_ciclo", "encerrar_ciclo"])
        self.assertEqual(rastro[1].valor_anterior, "aberto")
        self.assertEqual(rastro[1].novo_valor, "encerrado")

    def test_encerrar_de_novo_e_recusado(self):
        services.abrir_ciclo(self.cam, 2026, 9)
        services.encerrar_ciclo(self.cam, 2026, 9)

        with self.assertRaises(ValidationError) as bloco:
            services.encerrar_ciclo(self.cam, 2026, 9)

        self.assertIn("já está encerrado", str(bloco.exception))

    def test_encerrar_ciclo_inexistente(self):
        with self.assertRaises(services.CicloNaoEncontrado):
            services.encerrar_ciclo(self.cam, 2026, 9)

    def test_mes_invalido_e_recusado(self):
        with self.assertRaises(ValidationError):
            services.abrir_ciclo(self.cam, 2026, 13)

    def test_progresso_conta_os_dois_status(self):
        normativa.cadastrar_competencia(
            self.configurador,
            {"normativa": self.normativa.id, "ano": 2026, "mes": 8},
        )
        services.abrir_ciclo(self.cam, 2026, 9)
        services.abrir_ciclo(self.cam, 2026, 8)
        services.encerrar_ciclo(self.cam, 2026, 8)

        self.assertEqual(services.progresso_por_status(), {"aberto": 1, "encerrado": 1})

    def test_ciclo_aberto_rejeita_entrada_invalida(self):
        self.assertFalse(ciclo_aberto("ano", "mes"))
        self.assertFalse(ciclo_aberto(None, None))


class CicloApiTests(TestCase):
    def setUp(self):
        self.configurador = _pessoa("diana", "Configurador")
        self.cam = _pessoa("camila", "CAM/SECOGE")
        self.tecnico = _pessoa("ana", "Técnico")
        self.normativa = normativa.cadastrar_normativa(
            self.configurador,
            {
                "codigo": "CAM-1.2",
                "nome": "Critérios de avaliação e monitoramento 1.2",
                "vigencia_inicio": "2026-01-01",
            },
        )
        for mes in (8, 9):
            normativa.cadastrar_competencia(
                self.configurador,
                {"normativa": self.normativa.id, "ano": 2026, "mes": mes},
            )
        services.abrir_ciclo(self.cam, 2026, 8)
        services.abrir_ciclo(self.cam, 2026, 9)
        self.cliente = APIClient()

    def test_lista_ciclos_com_progresso(self):
        services.encerrar_ciclo(self.cam, 2026, 8)
        self.cliente.force_authenticate(user=self.tecnico)

        resposta = self.cliente.get("/api/apuracao/ciclos/")

        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(resposta.data["progresso"], {"aberto": 1, "encerrado": 1})
        self.assertEqual(
            [item["identificador"] for item in resposta.data["ciclos"]],
            ["2026-09", "2026-08"],
        )
        setembro = resposta.data["ciclos"][0]
        self.assertEqual(setembro["label"], "Setembro/2026")
        self.assertEqual(setembro["status"], "aberto")
        self.assertIsNone(setembro["encerrado_em"])

    def test_sem_login_a_lista_e_recusada(self):
        resposta = self.cliente.get("/api/apuracao/ciclos/")

        self.assertEqual(resposta.status_code, 403)

    def test_encerrar_pela_api(self):
        self.cliente.force_authenticate(user=self.cam)

        resposta = self.cliente.post("/api/apuracao/ciclos/2026-09/encerrar/")

        self.assertEqual(resposta.status_code, 200, resposta.data)
        self.assertEqual(resposta.data["status"], "encerrado")
        self.assertEqual(resposta.data["identificador"], "2026-09")
        self.assertIsNotNone(resposta.data["encerrado_em"])
        self.assertFalse(ciclo_aberto(2026, 9))

    def test_sem_permissao_a_api_responde_403(self):
        for usuario in (self.tecnico, self.configurador):
            with self.subTest(usuario=usuario.username):
                self.cliente.force_authenticate(user=usuario)
                resposta = self.cliente.post("/api/apuracao/ciclos/2026-09/encerrar/")
                self.assertEqual(resposta.status_code, 403)

        self.assertTrue(ciclo_aberto(2026, 9))

    def test_encerrar_inexistente_responde_404(self):
        self.cliente.force_authenticate(user=self.cam)

        resposta = self.cliente.post("/api/apuracao/ciclos/2026-07/encerrar/")

        self.assertEqual(resposta.status_code, 404)

    def test_encerrar_de_novo_responde_400(self):
        self.cliente.force_authenticate(user=self.cam)
        self.cliente.post("/api/apuracao/ciclos/2026-09/encerrar/")

        resposta = self.cliente.post("/api/apuracao/ciclos/2026-09/encerrar/")

        self.assertEqual(resposta.status_code, 400)
        self.assertIn("encerrado", str(resposta.data))

    def test_encerramento_aparece_na_auditoria(self):
        self.cliente.force_authenticate(user=self.cam)
        self.cliente.post("/api/apuracao/ciclos/2026-09/encerrar/")

        resposta = self.cliente.get("/api/auditoria/", {"componente": "apuracao"})

        self.assertEqual(resposta.status_code, 200)
        operacoes = {item["operacao"] for item in resposta.data}
        self.assertIn("encerrar_ciclo", operacoes)
        self.assertIn("abrir_ciclo", operacoes)

    def _competencia_de_julho(self):
        normativa.cadastrar_competencia(
            self.configurador,
            {"normativa": self.normativa.id, "ano": 2026, "mes": 7},
        )

    def test_abrir_pela_api(self):
        self._competencia_de_julho()
        self.cliente.force_authenticate(user=self.cam)

        resposta = self.cliente.post(
            "/api/apuracao/ciclos/",
            {"ano": 2026, "mes": 7},
            format="json",
        )

        self.assertEqual(resposta.status_code, 201, resposta.data)
        self.assertEqual(resposta.data["identificador"], "2026-07")
        self.assertEqual(resposta.data["status"], "aberto")
        self.assertEqual(resposta.data["label"], "Julho/2026")
        self.assertTrue(ciclo_aberto(2026, 7))
        rastro = consultar(entidade="ciclo", identificador="2026-07")
        self.assertEqual([item.operacao for item in rastro], ["abrir_ciclo"])
        self.assertEqual(rastro[0].usuario_identificacao, "camila")

    def test_abrir_sem_permissao_responde_403(self):
        self._competencia_de_julho()

        for usuario in (self.tecnico, self.configurador):
            with self.subTest(usuario=usuario.username):
                self.cliente.force_authenticate(user=usuario)
                resposta = self.cliente.post(
                    "/api/apuracao/ciclos/",
                    {"ano": 2026, "mes": 7},
                    format="json",
                )
                self.assertEqual(resposta.status_code, 403)

        self.assertFalse(ciclo_aberto(2026, 7))

    def test_abrir_sem_competencia_responde_400(self):
        self.cliente.force_authenticate(user=self.cam)

        resposta = self.cliente.post(
            "/api/apuracao/ciclos/",
            {"ano": 2026, "mes": 1},
            format="json",
        )

        self.assertEqual(resposta.status_code, 400)
        self.assertIn("competência cadastrada", str(resposta.data))
        self.assertFalse(ciclo_aberto(2026, 1))

    def test_abrir_ciclo_existente_responde_400(self):
        self.cliente.force_authenticate(user=self.cam)

        resposta = self.cliente.post(
            "/api/apuracao/ciclos/",
            {"ano": 2026, "mes": 9},
            format="json",
        )

        self.assertEqual(resposta.status_code, 400)
        self.assertIn("Já existe ciclo", str(resposta.data))


class CalculoTests(TestCase):
    def setUp(self):
        self.configurador = _pessoa("diana", "Configurador")
        self.cam = _pessoa("camila", "CAM/SECOGE")
        self.tecnico = _pessoa("ana", "Técnico")
        self.d1 = Distrito.objects.create(nome="Distrito 1")
        self.d2 = Distrito.objects.create(nome="Distrito 2")
        self.u1 = Unidade.objects.create(nome="USF Centro", distrito=self.d1, tipo="USF", cnes="1111111")
        self.u2 = Unidade.objects.create(nome="UBT Norte", distrito=self.d1, tipo="UBT", cnes="2222222")
        self.u9 = Unidade.objects.create(nome="USF Sul", distrito=self.d2, tipo="USF", cnes="3333333")
        self.documento = normativa.cadastrar_normativa(
            self.configurador,
            {
                "codigo": "CAM-1.2",
                "nome": "Critérios de avaliação e monitoramento 1.2",
                "vigencia_inicio": "2026-01-01",
            },
        )

    def _indicador(
        self,
        codigo,
        nome,
        *,
        forma="proporcao",
        nivel="indicador",
        pai="",
        peso="10",
        meta="100",
        excepcional=None,
        cargo="",
    ):
        dados = {
            "normativa": self.documento.id,
            "codigo": codigo,
            "nome": nome,
            "forma_calculo": forma,
            "nivel": nivel,
        }
        if pai:
            dados["codigo_pai"] = pai
        indicador = normativa.cadastrar_indicador(self.configurador, dados)
        regra = {"indicador": indicador.id, "peso_portaria": peso}
        if cargo:
            regra["cargo"] = cargo
        if meta is not None:
            regra["meta"] = meta
        if excepcional is not None:
            regra["peso_excepcional"] = excepcional
        normativa.configurar_regra(self.configurador, regra)
        return indicador

    def _encerrar(self):
        normativa.cadastrar_competencia(
            self.configurador,
            {"normativa": self.documento.id, "ano": 2026, "mes": 9},
        )
        services.abrir_ciclo(self.cam, 2026, 9)
        services.encerrar_ciclo(self.cam, 2026, 9)

    def _avaliado(self, nome, email, unidade, distrito, perfil="gestor"):
        return Avaliado.objects.create(
            nome=nome,
            email=email,
            perfil=perfil,
            unidade=unidade,
            distrito=distrito,
        )

    def _lancar(self, avaliado, indicador, valor):
        return RegistroIndicador.objects.create(
            ano=2026,
            mes=9,
            avaliado_id=avaliado.id,
            avaliado_nome=avaliado.nome,
            unidade_id=avaliado.unidade_id or "",
            distrito_id=avaliado.distrito_id or "",
            indicador_id=indicador.id,
            indicador_codigo=indicador.codigo,
            indicador_nome=indicador.nome,
            valor=valor,
            status="enviado",
        )

    def _resultado(self, avaliado):
        return ResultadoAvaliado.objects.get(ano=2026, mes=9, avaliado_id=avaliado.id)

    def _indicador_calculado(self, avaliado, codigo):
        return ResultadoIndicador.objects.get(
            resultado__avaliado_id=avaliado.id,
            indicador_codigo=codigo,
        )

    def test_proporcao_limita_ao_peso_e_soma_so_o_primeiro_nivel(self):
        cobertura = self._indicador("1", "Cobertura", peso="20", meta="6")
        prazo = self._indicador("2", "Prazo", peso="10", meta="6")
        self._encerrar()
        ana = self._avaliado("Ana", "ana@exemplo.test", self.u1, self.d1)
        self._lancar(ana, cobertura, "5")
        self._lancar(ana, prazo, "12")

        calculo.calcular(self.cam, 2026, 9)

        self.assertEqual(self._indicador_calculado(ana, "1").pontos, Decimal("16.7"))
        self.assertEqual(self._indicador_calculado(ana, "2").pontos, Decimal("10.0"))
        self.assertEqual(self._resultado(ana).nota, Decimal("26.7"))

    def test_nota_informada(self):
        indicador = self._indicador("1", "Satisfação", forma="nota_informada", peso="25", meta=None)
        self._encerrar()
        ana = self._avaliado("Ana", "ana@exemplo.test", self.u1, self.d1)
        self._lancar(ana, indicador, "80")

        calculo.calcular(self.cam, 2026, 9)

        item = self._indicador_calculado(ana, "1")
        self.assertEqual(item.pontos, Decimal("20.0"))
        self.assertEqual(item.nota, Decimal("80.0"))
        self.assertFalse(item.pendente_zerar)
        self.assertEqual(self._resultado(ana).nota, Decimal("20.0"))

    def test_media_dos_subindicadores_nao_soma_os_filhos(self):
        pai = self._indicador("2", "Gestão", forma="media_subindicadores", peso="40", meta=None)
        filho_a = self._indicador(
            "2.1",
            "Abono",
            forma="nota_informada",
            nivel="subindicador",
            pai="2",
            peso="20",
            meta=None,
        )
        filho_b = self._indicador(
            "2.2",
            "Prazo interno",
            forma="nota_informada",
            nivel="subindicador",
            pai="2",
            peso="20",
            meta=None,
        )
        self._encerrar()
        ana = self._avaliado("Ana", "ana@exemplo.test", self.u1, self.d1)
        self._lancar(ana, pai, None)
        self._lancar(ana, filho_a, "80")
        self._lancar(ana, filho_b, "60")

        calculo.calcular(self.cam, 2026, 9)

        self.assertEqual(self._indicador_calculado(ana, "2").nota, Decimal("70.0"))
        self.assertEqual(self._indicador_calculado(ana, "2").pontos, Decimal("28.0"))
        self.assertEqual(self._indicador_calculado(ana, "2.1").pontos, Decimal("16.0"))
        self.assertEqual(self._resultado(ana).nota, Decimal("28.0"))

    def test_media_nao_ignora_filho_sem_valor(self):
        pai = self._indicador("2", "Gestão", forma="media_subindicadores", peso="40", meta=None)
        filho_a = self._indicador(
            "2.1",
            "Abono",
            forma="nota_informada",
            nivel="subindicador",
            pai="2",
            peso="10",
            meta=None,
        )
        filho_b = self._indicador(
            "2.2",
            "Prazo interno",
            forma="nota_informada",
            nivel="subindicador",
            pai="2",
            peso="10",
            meta=None,
        )
        self._encerrar()
        ana = self._avaliado("Ana", "ana@exemplo.test", self.u1, self.d1)
        self._lancar(ana, pai, None)
        self._lancar(ana, filho_a, "100")
        self._lancar(ana, filho_b, None)

        resultado = calculo.calcular(self.cam, 2026, 9)

        self.assertIsNone(self._indicador_calculado(ana, "2").pontos)
        self.assertEqual(self._indicador_calculado(ana, "2").motivo, "depende_de_pendencia")
        self.assertFalse(self._indicador_calculado(ana, "2").pendente_zerar)
        self.assertTrue(self._indicador_calculado(ana, "2.2").pendente_zerar)
        self.assertIsNone(self._indicador_calculado(ana, "2.2").pontos)
        self.assertEqual(self._resultado(ana).nota, Decimal("0.0"))
        self.assertEqual(
            [(item["indicador_codigo"], item["motivo"]) for item in resultado["pendencias"]],
            [("2.2", "sem_valor")],
        )

        with self.assertRaises(ValidationError):
            calculo.homologar(self.cam, 2026, 9)

        calculo.homologar(
            self.cam,
            2026,
            9,
            zerados=[{"avaliado_id": ana.id, "indicador_id": filho_b.id}],
        )

        self.assertEqual(self._indicador_calculado(ana, "2.2").pontos, Decimal("0.0"))
        self.assertTrue(self._indicador_calculado(ana, "2.2").zerado)
        self.assertEqual(self._indicador_calculado(ana, "2").pontos, Decimal("20.0"))
        self.assertEqual(self._resultado(ana).nota, Decimal("20.0"))

    def test_peso_excepcional_substitui_o_da_portaria_inclusive_zero(self):
        comum = self._indicador("1", "Cobertura", peso="20", meta="10", excepcional="15")
        zerado = self._indicador("3", "Extra", peso="20", meta="10", excepcional="0")
        self._encerrar()
        ana = self._avaliado("Ana", "ana@exemplo.test", self.u1, self.d1)
        self._lancar(ana, comum, "10")
        self._lancar(ana, zerado, "10")

        calculo.calcular(self.cam, 2026, 9)

        self.assertEqual(self._indicador_calculado(ana, "1").pontos, Decimal("15.0"))
        self.assertEqual(self._indicador_calculado(ana, "1").peso_vigente, Decimal("15.00"))
        item = self._indicador_calculado(ana, "3")
        self.assertEqual(item.pontos, Decimal("0.0"))
        self.assertFalse(item.pendente_zerar)
        self.assertEqual(self._resultado(ana).nota, Decimal("15.0"))

    def test_arredonda_meio_para_cima(self):
        indicador = self._indicador("1", "Relatórios", peso="5", meta="4")
        self._encerrar()
        ana = self._avaliado("Ana", "ana@exemplo.test", self.u1, self.d1)
        self._lancar(ana, indicador, "1")

        calculo.calcular(self.cam, 2026, 9)

        self.assertEqual(self._resultado(ana).nota, Decimal("1.3"))

    def test_regra_geral_vale_para_todos_os_avaliados(self):
        from apps.normativa.interface import regras_para_apuracao

        indicador = self._indicador("1", "Cobertura", peso="10", meta="10")
        normativa.configurar_regra(
            self.configurador,
            {"indicador": indicador.id, "cargo": "gg", "peso_portaria": "50", "meta": "10"},
        )
        self._encerrar()
        self.assertEqual(
            len([regra for regra in regras_para_apuracao(ano=2026, mes=9) if regra.indicador_codigo == "1"]),
            2,
        )
        ana = self._avaliado("Ana", "ana@exemplo.test", self.u1, self.d1)
        self._lancar(ana, indicador, "10")

        calculo.calcular(self.cam, 2026, 9)

        self.assertEqual(self._resultado(ana).nota, Decimal("10.0"))

    def test_medias_de_unidade_e_distrito(self):
        indicador = self._indicador("1", "Cobertura", peso="20", meta="200")
        self._encerrar()
        ana = self._avaliado("Ana", "ana@exemplo.test", self.u1, self.d1)
        bia = self._avaliado("Bia", "bia@exemplo.test", self.u1, self.d1)
        caio = self._avaliado("Caio", "caio@exemplo.test", self.u2, self.d1)
        dina = self._avaliado("Dina", "dina@exemplo.test", None, self.d1, perfil="coordenador")
        eva = self._avaliado("Eva", "eva@exemplo.test", self.u9, self.d2)
        self._lancar(ana, indicador, "100")
        self._lancar(bia, indicador, "101")
        self._lancar(caio, indicador, "0")
        self._lancar(dina, indicador, "100")
        self._lancar(eva, indicador, "200")

        calculo.calcular(self.cam, 2026, 9)
        resumo = calculo.consultar_resumo(2026, 9)

        self.assertEqual(self._resultado(ana).nota, Decimal("10.0"))
        self.assertEqual(self._resultado(bia).nota, Decimal("10.1"))
        self.assertEqual(self._resultado(dina).unidade_id, "")
        unidades = {item["unidade_id"]: item for item in resumo["unidades"]}
        distritos = {item["distrito_id"]: item for item in resumo["distritos"]}
        self.assertEqual(unidades[self.u1.id]["nota"], "10.1")
        self.assertEqual(unidades[self.u1.id]["quantidade"], 2)
        self.assertEqual(unidades[self.u2.id]["nota"], "0.0")
        self.assertNotIn("", unidades)
        self.assertEqual(distritos[self.d1.id]["nota"], "7.5")
        self.assertEqual(distritos[self.d1.id]["quantidade"], 4)
        self.assertEqual(distritos[self.d2.id]["nota"], "20.0")

    def test_sem_valor_ou_sem_meta_fica_pendente_ate_a_confirmacao(self):
        com_valor = self._indicador("1", "Cobertura", peso="10", meta="10")
        sem_valor = self._indicador("2", "Prazo", peso="10", meta="10")
        sem_meta = self._indicador("3", "Relatórios", peso="10", meta=None)
        self._encerrar()
        ana = self._avaliado("Ana", "ana@exemplo.test", self.u1, self.d1)
        self._lancar(ana, com_valor, "10")
        self._lancar(ana, sem_valor, None)
        self._lancar(ana, sem_meta, "5")

        antes = calculo.calcular(self.cam, 2026, 9)

        self.assertEqual(self._resultado(ana).nota, Decimal("10.0"))
        self.assertIsNone(self._indicador_calculado(ana, "2").pontos)
        self.assertEqual(self._indicador_calculado(ana, "2").motivo, "sem_valor")
        self.assertEqual(self._indicador_calculado(ana, "3").motivo, "sem_meta")
        self.assertEqual(
            {item["indicador_codigo"] for item in antes["pendencias"]},
            {"2", "3"},
        )
        self.assertEqual(resultados_publicados(2026, 9), [])
        self.assertFalse(resultado_do_avaliado(ana.id, 2026, 9).publicado)

        with self.assertRaises(ValidationError):
            calculo.homologar(self.cam, 2026, 9, zerados=[{"avaliado_id": ana.id, "indicador_id": sem_valor.id}])

        self.assertFalse(Homologacao.objects.get(ano=2026, mes=9).situacao == SituacaoApuracao.PUBLICADA)

        calculo.homologar(self.cam, 2026, 9, confirmar_zerados=True)

        self.assertEqual(self._indicador_calculado(ana, "2").pontos, Decimal("0.0"))
        self.assertTrue(self._indicador_calculado(ana, "2").zerado)
        self.assertEqual(self._indicador_calculado(ana, "3").pontos, Decimal("0.0"))
        self.assertEqual(self._resultado(ana).nota, Decimal("10.0"))
        homologacao = Homologacao.objects.get(ano=2026, mes=9)
        self.assertEqual(homologacao.situacao, SituacaoApuracao.PUBLICADA)
        self.assertIsNotNone(homologacao.homologada_em)
        self.assertIsNotNone(homologacao.publicada_em)
        self.assertTrue(homologacao.confirmou_zerados)
        publicados = resultados_publicados(2026, 9)
        self.assertEqual(len(publicados), 1)
        self.assertEqual(publicados[0].nota, Decimal("10.0"))
        self.assertTrue(resultado_do_avaliado(ana.id, 2026, 9).publicado)
        operacoes = [item.operacao for item in consultar(identificador="2026-09")]
        self.assertIn("calcular", operacoes)
        self.assertIn("confirmar_zerados", operacoes)
        self.assertIn("homologar_resultado", operacoes)
        confirmacao = next(item for item in consultar(identificador="2026-09") if item.operacao == "confirmar_zerados")
        self.assertEqual(confirmacao.usuario_identificacao, "camila")
        self.assertIn(ana.id, confirmacao.novo_valor)

    def test_homologar_sem_pendencia_publica_e_nao_exige_confirmacao(self):
        indicador = self._indicador("1", "Cobertura", peso="10", meta="10")
        self._encerrar()
        ana = self._avaliado("Ana", "ana@exemplo.test", self.u1, self.d1)
        self._lancar(ana, indicador, "10")
        calculo.calcular(self.cam, 2026, 9)

        calculo.homologar(self.cam, 2026, 9)

        self.assertEqual(Homologacao.objects.get(ano=2026, mes=9).situacao, SituacaoApuracao.PUBLICADA)
        operacoes = [item.operacao for item in consultar(identificador="2026-09")]
        self.assertIn("homologar_resultado", operacoes)
        self.assertNotIn("confirmar_zerados", operacoes)
        with self.assertRaises(ValidationError):
            calculo.homologar(self.cam, 2026, 9)
        with self.assertRaises(ValidationError):
            calculo.calcular(self.cam, 2026, 9)

    def test_sem_permissao_nao_calcula_nem_homologa(self):
        indicador = self._indicador("1", "Cobertura", peso="10", meta="10")
        self._encerrar()
        ana = self._avaliado("Ana", "ana@exemplo.test", self.u1, self.d1)
        self._lancar(ana, indicador, "10")

        for usuario in (self.tecnico, self.configurador):
            with self.subTest(usuario=usuario.username):
                with self.assertRaises(PermissionDenied):
                    calculo.calcular(usuario, 2026, 9)
                with self.assertRaises(PermissionDenied):
                    calculo.homologar(usuario, 2026, 9)

        self.assertFalse(ResultadoAvaliado.objects.exists())

    def test_ciclo_aberto_nao_calcula(self):
        self._indicador("1", "Cobertura", peso="10", meta="10")
        normativa.cadastrar_competencia(
            self.configurador,
            {"normativa": self.documento.id, "ano": 2026, "mes": 9},
        )
        services.abrir_ciclo(self.cam, 2026, 9)

        with self.assertRaises(ValidationError) as bloco:
            calculo.calcular(self.cam, 2026, 9)

        self.assertIn("encerrado", str(bloco.exception))

    def test_recalcular_avaliado_atualiza_as_medias_e_mantem_a_publicacao(self):
        indicador = self._indicador("1", "Cobertura", peso="10", meta="10")
        self._encerrar()
        ana = self._avaliado("Ana", "ana@exemplo.test", self.u1, self.d1)
        bia = self._avaliado("Bia", "bia@exemplo.test", self.u1, self.d1)
        lancamento = self._lancar(ana, indicador, "10")
        self._lancar(bia, indicador, "10")
        calculo.calcular(self.cam, 2026, 9)
        calculo.homologar(self.cam, 2026, 9)
        lancamento.valor = Decimal("0")
        lancamento.save(update_fields=["valor"])

        with self.assertRaises(PermissionDenied):
            recalcular_avaliado(self.tecnico, ana.id, 2026, 9)

        recalculado = recalcular_avaliado(self.cam, ana.id, 2026, 9)

        self.assertEqual(recalculado.nota, Decimal("0.0"))
        self.assertTrue(recalculado.publicado)
        self.assertEqual(self._resultado(bia).nota, Decimal("10.0"))
        resumo = calculo.consultar_resumo(2026, 9)
        unidade = next(item for item in resumo["unidades"] if item["unidade_id"] == self.u1.id)
        self.assertEqual(unidade["nota"], "5.0")
        self.assertEqual(Homologacao.objects.get(ano=2026, mes=9).situacao, SituacaoApuracao.PUBLICADA)
        rastro = consultar(entidade="resultado_avaliado", identificador=f"2026-09:{ana.id}")
        self.assertEqual(rastro[-1].operacao, "recalcular_avaliado")
        self.assertEqual(rastro[-1].valor_anterior, "10.0")
        self.assertEqual(rastro[-1].novo_valor, "0.0")


class ApuracaoApiTests(TestCase):
    def setUp(self):
        self.configurador = _pessoa("diana", "Configurador")
        self.cam = _pessoa("camila", "CAM/SECOGE")
        self.tecnico = _pessoa("ana", "Técnico")
        self.login_gestor = _pessoa("bruno", "Avaliado")
        self.d1 = Distrito.objects.create(nome="Distrito 1")
        self.d2 = Distrito.objects.create(nome="Distrito 2")
        self.u1 = Unidade.objects.create(nome="USF Centro", distrito=self.d1, tipo="USF", cnes="1111111")
        self.u2 = Unidade.objects.create(nome="UBT Norte", distrito=self.d2, tipo="UBT", cnes="2222222")
        self.documento = normativa.cadastrar_normativa(
            self.configurador,
            {
                "codigo": "CAM-1.2",
                "nome": "Critérios de avaliação e monitoramento 1.2",
                "vigencia_inicio": "2026-01-01",
            },
        )
        self.indicador = normativa.cadastrar_indicador(
            self.configurador,
            {"normativa": self.documento.id, "codigo": "1", "nome": "Cobertura"},
        )
        normativa.configurar_regra(
            self.configurador,
            {"indicador": self.indicador.id, "peso_portaria": "10", "meta": "10"},
        )
        normativa.cadastrar_competencia(
            self.configurador,
            {"normativa": self.documento.id, "ano": 2026, "mes": 9},
        )
        services.abrir_ciclo(self.cam, 2026, 9)
        services.encerrar_ciclo(self.cam, 2026, 9)
        self.ana = Avaliado.objects.create(
            nome="Ana",
            email="ana@exemplo.test",
            perfil="gestor",
            unidade=self.u1,
            distrito=self.d1,
            usuario=self.login_gestor,
        )
        self.bia = Avaliado.objects.create(
            nome="Bia",
            email="bia@exemplo.test",
            perfil="gestor",
            unidade=self.u2,
            distrito=self.d2,
        )
        RegistroIndicador.objects.create(
            ano=2026,
            mes=9,
            avaliado_id=self.ana.id,
            avaliado_nome="Ana",
            unidade_id=self.u1.id,
            distrito_id=self.d1.id,
            indicador_id=self.indicador.id,
            indicador_codigo="1",
            indicador_nome="Cobertura",
            valor=Decimal("10"),
            status="enviado",
        )
        RegistroIndicador.objects.create(
            ano=2026,
            mes=9,
            avaliado_id=self.bia.id,
            avaliado_nome="Bia",
            unidade_id=self.u2.id,
            distrito_id=self.d2.id,
            indicador_id=self.indicador.id,
            indicador_codigo="1",
            indicador_nome="Cobertura",
            valor=None,
            status="rascunho",
        )
        self.cliente = APIClient()

    def test_calcular_listar_e_homologar_publica(self):
        self.cliente.force_authenticate(user=self.cam)

        calculado = self.cliente.post("/api/apuracao/ciclos/2026-09/calcular/")

        self.assertEqual(calculado.status_code, 200, calculado.data)
        self.assertEqual(calculado.data["situacao"], "calculada")
        self.assertFalse(calculado.data["publicada"])
        self.assertEqual(len(calculado.data["pendencias"]), 1)
        self.assertEqual(calculado.data["pendencias"][0]["avaliado_id"], self.bia.id)

        sem_confirmacao = self.cliente.post("/api/apuracao/ciclos/2026-09/homologar/", {}, format="json")

        self.assertEqual(sem_confirmacao.status_code, 400)
        self.assertIn("zerados", str(sem_confirmacao.data))
        self.assertFalse(Homologacao.objects.get(ano=2026, mes=9).situacao == SituacaoApuracao.PUBLICADA)

        homologado = self.cliente.post(
            "/api/apuracao/ciclos/2026-09/homologar/",
            {"confirmar_zerados": True},
            format="json",
        )

        self.assertEqual(homologado.status_code, 200, homologado.data)
        self.assertTrue(homologado.data["publicada"])
        self.assertEqual(homologado.data["situacao"], "publicada")
        self.assertEqual(homologado.data["pendencias"], [])
        consulta = self.cliente.get("/api/apuracao/resultados/", {"ano": 2026, "mes": 9})
        self.assertEqual(consulta.status_code, 200)
        notas = {item["avaliado_id"]: item["nota"] for item in consulta.data["avaliados"]}
        self.assertEqual(notas[self.ana.id], "10.0")
        self.assertEqual(notas[self.bia.id], "0.0")
        resumo = self.cliente.get("/api/apuracao/resumo/", {"ano": 2026, "mes": 9})
        self.assertEqual(resumo.status_code, 200)
        self.assertEqual(
            {item["unidade_id"] for item in resumo.data["unidades"]},
            {self.u1.id, self.u2.id},
        )
        self.assertTrue(resumo.data["publicada"])

    def test_sem_permissao_a_api_responde_403(self):
        for usuario in (self.tecnico, self.configurador, self.login_gestor):
            with self.subTest(usuario=usuario.username):
                self.cliente.force_authenticate(user=usuario)
                self.assertEqual(self.cliente.post("/api/apuracao/ciclos/2026-09/calcular/").status_code, 403)
                self.assertEqual(self.cliente.post("/api/apuracao/ciclos/2026-09/homologar/").status_code, 403)
                self.assertEqual(
                    self.cliente.get("/api/apuracao/resultados/", {"ano": 2026, "mes": 9}).status_code,
                    403,
                )

        self.assertFalse(ResultadoAvaliado.objects.exists())

    def test_resumo_respeita_o_escopo_e_o_cam_ve_o_municipio(self):
        calculo.calcular(self.cam, 2026, 9)
        self.cliente.force_authenticate(user=self.login_gestor)

        recorte = self.cliente.get("/api/apuracao/resumo/", {"ano": 2026, "mes": 9})

        self.assertEqual(recorte.status_code, 200)
        self.assertEqual([item["unidade_id"] for item in recorte.data["unidades"]], [self.u1.id])
        self.assertEqual([item["distrito_id"] for item in recorte.data["distritos"]], [self.d1.id])

        self.cliente.force_authenticate(user=self.cam)
        municipio = self.cliente.get("/api/apuracao/resumo/", {"ano": 2026, "mes": 9})
        self.assertEqual(len(municipio.data["unidades"]), 2)
        self.assertEqual(len(municipio.data["distritos"]), 2)

    def test_calcular_sem_ciclo_responde_404_e_ciclo_aberto_responde_400(self):
        self.cliente.force_authenticate(user=self.cam)

        inexistente = self.cliente.post("/api/apuracao/ciclos/2026-08/calcular/")

        self.assertEqual(inexistente.status_code, 404)

        Ciclo.objects.filter(ano=2026, mes=9).update(status=StatusCiclo.ABERTO)
        aberto = self.cliente.post("/api/apuracao/ciclos/2026-09/calcular/")
        self.assertEqual(aberto.status_code, 400)
        self.assertIn("encerrado", str(aberto.data))

    def test_resumo_sem_ano_responde_400(self):
        self.cliente.force_authenticate(user=self.cam)

        resposta = self.cliente.get("/api/apuracao/resumo/")

        self.assertEqual(resposta.status_code, 400)
