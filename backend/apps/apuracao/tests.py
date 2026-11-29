from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.exceptions import PermissionDenied, ValidationError
from django.test import TestCase
from rest_framework.test import APIClient

from apps.auditoria.interface import consultar
from apps.normativa import services as normativa

from . import services
from .interface import ciclo_aberto
from .models import Ciclo, StatusCiclo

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
