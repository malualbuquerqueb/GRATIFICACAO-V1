from types import SimpleNamespace

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission
from django.core.exceptions import PermissionDenied, ValidationError
from django.test import TestCase
from rest_framework.test import APIClient

from apps.apuracao import services as apuracao
from apps.auditoria.interface import consultar
from apps.cadastro.models import Avaliado, Distrito, Unidade
from apps.normativa import services as normativa

from . import services
from .interface import registros_da_competencia
from .models import RegistroIndicador, StatusRegistro

SENHA = "Senha-de-teste-123"


def _pessoa(username, papel=None, nome=""):
    usuario = get_user_model().objects.create_user(username, password=SENHA, first_name=nome)
    if papel:
        usuario.groups.add(Group.objects.get(name=papel))
    return usuario


def _request(usuario):
    return SimpleNamespace(user=usuario, auth=None)


class CenarioColeta(TestCase):
    def setUp(self):
        self.configurador = _pessoa("diana", "Configurador", "Diana")
        self.cam = _pessoa("camila", "CAM/SECOGE", "Camila")
        self.tecnico = _pessoa("ana", "Técnico", "Ana")
        self.tecnico_fora = _pessoa("lia", "Técnico", "Lia")
        self.login_avaliado = _pessoa("bruno", "Avaliado", "Bruno")

        self.d1 = Distrito.objects.create(nome="Distrito 1")
        self.d2 = Distrito.objects.create(nome="Distrito 2")
        self.u1 = Unidade.objects.create(nome="USF Centro", distrito=self.d1, tipo="USF", cnes="1111111")
        self.u2 = Unidade.objects.create(nome="UBT Norte", distrito=self.d1, tipo="UBT", cnes="2222222")
        self.u9 = Unidade.objects.create(nome="USF Fora", distrito=self.d2, tipo="USF", cnes="9999999")

        self.us1 = self._avaliado("Bruno Gestor", "bruno@exemplo.test", "gestor", self.u1, self.d1, self.login_avaliado)
        self.us2 = self._avaliado("Carla Gestor", "carla@exemplo.test", "gestor", self.u2, self.d1)
        self._avaliado("Inativo", "inativo@exemplo.test", "gestor", self.u1, self.d1, status="Inativo")
        self.us9 = self._avaliado("Eva Gestor", "eva@exemplo.test", "gestor", self.u9, self.d2)
        self.us_coord = self._avaliado(
            "Mario Coord",
            "mario@exemplo.test",
            "coordenador",
            None,
            self.d1,
            self.tecnico,
        )
        self.us_coord2 = self._avaliado(
            "Lia Coord",
            "lia@exemplo.test",
            "coordenador",
            None,
            self.d2,
            self.tecnico_fora,
        )

        documento = normativa.cadastrar_normativa(
            self.configurador,
            {
                "codigo": "CAM-1.2",
                "nome": "Critérios de avaliação e monitoramento 1.2",
                "vigencia_inicio": "2026-01-01",
            },
        )
        self.indicador_a = normativa.cadastrar_indicador(
            self.configurador,
            {"normativa": documento.id, "codigo": "1", "nome": "Cobertura", "formula": "feitos / total"},
        )
        self.indicador_b = normativa.cadastrar_indicador(
            self.configurador,
            {"normativa": documento.id, "codigo": "2", "nome": "Prazo", "formula": "no prazo / total"},
        )
        normativa.configurar_regra(
            self.configurador,
            {"indicador": self.indicador_a.id, "peso_portaria": "20", "meta": "90"},
        )
        normativa.configurar_regra(
            self.configurador,
            {"indicador": self.indicador_b.id, "peso_portaria": "10", "meta": "80"},
        )
        normativa.cadastrar_competencia(
            self.configurador,
            {"normativa": documento.id, "ano": 2026, "mes": 9},
        )
        normativa.cadastrar_competencia(
            self.configurador,
            {"normativa": documento.id, "ano": 2026, "mes": 8},
        )
        apuracao.abrir_ciclo(self.cam, 2026, 9)
        self.req = _request(self.tecnico)

    def _avaliado(self, nome, email, perfil, unidade, distrito, usuario=None, status="Ativo"):
        return Avaliado.objects.create(
            nome=nome,
            email=email,
            perfil=perfil,
            unidade=unidade,
            distrito=distrito,
            usuario=usuario,
            status=status,
        )

    def _registro(self, avaliado, codigo="1"):
        return RegistroIndicador.objects.get(
            ano=2026,
            mes=9,
            avaliado_id=avaliado.id,
            indicador_codigo=codigo,
        )


class ColetaServiceTests(CenarioColeta):
    def test_gera_um_rascunho_por_avaliado_ativo_e_indicador(self):
        registros = services.listar(self.req, 2026, 9)

        pessoas = {self.us1.id, self.us2.id, self.us_coord.id}
        self.assertEqual(len(registros), 6)
        self.assertEqual({item.avaliado_id for item in registros}, pessoas)
        self.assertTrue(all(item.status == StatusRegistro.RASCUNHO for item in registros))
        self.assertEqual(self._registro(self.us1).meta, 90)
        self.assertEqual(self._registro(self.us1).unidade_id, self.u1.id)
        self.assertEqual(self._registro(self.us_coord).unidade_id, "")
        self.assertFalse(
            RegistroIndicador.objects.filter(avaliado_id__in=[self.us9.id, self.us_coord2.id]).exists()
        )
        self.assertFalse(RegistroIndicador.objects.filter(avaliado_nome="Inativo").exists())

        de_novo = services.listar(self.req, 2026, 9)
        self.assertEqual(len(de_novo), 6)
        self.assertEqual(RegistroIndicador.objects.filter(ano=2026, mes=9).count(), 6)

    def test_sem_ciclo_nao_gera_e_nao_grava(self):
        self.assertEqual(services.listar(self.req, 2026, 8), [])
        self.assertFalse(RegistroIndicador.objects.filter(mes=8).exists())

        services.listar(self.req, 2026, 9)
        apuracao.encerrar_ciclo(self.cam, 2026, 9)
        registro = self._registro(self.us1)

        with self.assertRaises(ValidationError) as bloco:
            services.salvar_rascunho(self.tecnico, self.req, registro.id, 80)
        self.assertIn("não está aberto", str(bloco.exception))

        with self.assertRaises(ValidationError):
            services.enviar(self.tecnico, self.req, 2026, 9)

    def test_so_o_tecnico_lanca_e_so_no_proprio_escopo(self):
        services.listar(self.req, 2026, 9)
        services.listar(_request(self.tecnico_fora), 2026, 9)
        registro = self._registro(self.us1)
        de_fora = self._registro(self.us9)

        for usuario in (self.login_avaliado, self.cam, self.configurador):
            with self.subTest(usuario=usuario.username):
                with self.assertRaises(PermissionDenied):
                    services.salvar_rascunho(usuario, _request(usuario), registro.id, 80)

        with self.assertRaises(services.RegistroNaoEncontrado):
            services.salvar_rascunho(self.tecnico_fora, _request(self.tecnico_fora), registro.id, 80)

        salvo = services.salvar_rascunho(self.tecnico, self.req, registro.id, "80.5", "evidência")
        self.assertEqual(salvo.valor, 80.5)
        self.assertEqual(salvo.observacoes, "evidência")
        self.assertEqual(salvo.status, StatusRegistro.RASCUNHO)
        self.assertEqual(salvo.responsavel_nome, "Ana")
        self.assertEqual(de_fora.valor, None)

        rastro = consultar(entidade="registro_indicador", identificador=str(registro.id))
        self.assertEqual(rastro[-1].operacao, "salvar_rascunho")
        self.assertEqual(rastro[-1].usuario_identificacao, "ana")
        self.assertEqual(registro.historico.count(), 1)

    def test_envio_em_lote_exige_valor_e_nao_volta_atras(self):
        services.listar(self.req, 2026, 9)
        primeiro = self._registro(self.us1, "1")
        segundo = self._registro(self.us1, "2")
        outro = self._registro(self.us2, "1")
        services.salvar_rascunho(self.tecnico, self.req, primeiro.id, 70)
        services.salvar_rascunho(self.tecnico, self.req, outro.id, 60)

        with self.assertRaises(ValidationError):
            services.enviar(self.tecnico, self.req, 2026, 9, ids=[primeiro.id, segundo.id])
        primeiro.refresh_from_db()
        segundo.refresh_from_db()
        self.assertEqual(primeiro.status, StatusRegistro.RASCUNHO)
        self.assertEqual(segundo.status, StatusRegistro.RASCUNHO)

        enviados = services.enviar(self.tecnico, self.req, 2026, 9, avaliado_id=self.us1.id)
        self.assertEqual([item.id for item in enviados], [primeiro.id])
        primeiro.refresh_from_db()
        outro.refresh_from_db()
        self.assertEqual(primeiro.status, StatusRegistro.ENVIADO)
        self.assertEqual(outro.status, StatusRegistro.RASCUNHO)

        with self.assertRaises(ValidationError) as bloco:
            services.salvar_rascunho(self.tecnico, self.req, primeiro.id, 71)
        self.assertIn("enviado", str(bloco.exception))

        with self.assertRaises(ValidationError):
            services.enviar(self.tecnico, self.req, 2026, 9, ids=[primeiro.id])

        rastro = consultar(entidade="registro_indicador", identificador=str(primeiro.id))
        self.assertEqual([item.operacao for item in rastro], ["salvar_rascunho", "enviar_registro"])

    def test_envio_da_competencia_so_leva_rascunho_com_valor(self):
        services.listar(self.req, 2026, 9)
        services.salvar_rascunho(self.tecnico, self.req, self._registro(self.us2, "2").id, 40)

        enviados = services.enviar(self.tecnico, self.req, 2026, 9)

        self.assertEqual(len(enviados), 1)
        self.assertEqual(enviados[0].avaliado_id, self.us2.id)
        self.assertEqual(
            RegistroIndicador.objects.filter(ano=2026, mes=9, status=StatusRegistro.RASCUNHO).count(),
            5,
        )

    def test_registros_da_competencia_expoe_valor_avaliado_e_indicador(self):
        services.listar(self.req, 2026, 9)
        services.listar(_request(self.tecnico_fora), 2026, 9)
        services.salvar_rascunho(self.tecnico, self.req, self._registro(self.us1).id, 80)

        coletados = registros_da_competencia(2026, 9)
        por_chave = {(item.avaliado_id, item.indicador_codigo): item for item in coletados}

        self.assertEqual(len(coletados), 10)
        preenchido = por_chave[(self.us1.id, "1")]
        self.assertEqual(preenchido.valor, 80)
        self.assertEqual(preenchido.indicador_id, self.indicador_a.id)
        self.assertEqual(preenchido.unidade_id, self.u1.id)
        self.assertIsNone(por_chave[(self.us1.id, "2")].valor)
        self.assertEqual(registros_da_competencia("ano", "mes"), [])

    def test_nao_cria_permissao_de_validar(self):
        self.assertFalse(
            Permission.objects.filter(content_type__app_label="acesso", codename="validar_resultado").exists()
        )


class ColetaApiTests(CenarioColeta):
    def setUp(self):
        super().setUp()
        self.cliente = APIClient()

    def test_lista_filtra_status_e_avaliado(self):
        self.cliente.force_authenticate(user=self.tecnico)
        services.listar(self.req, 2026, 9)
        services.salvar_rascunho(
            self.tecnico,
            self.req,
            self._registro(self.us1).id,
            80,
        )
        services.enviar(self.tecnico, self.req, 2026, 9, avaliado_id=self.us1.id)

        resposta = self.cliente.get("/api/coleta/registros/", {"ano": 2026, "mes": 9, "avaliado": self.us1.id})
        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(
            sorted(item["indicadorCodigo"] for item in resposta.data),
            ["1", "2"],
        )
        enviado = next(item for item in resposta.data if item["indicadorCodigo"] == "1")
        self.assertEqual(enviado["status"], "Enviado")
        self.assertEqual(enviado["avaliadoId"], self.us1.id)
        self.assertEqual(enviado["avaliadoNome"], "Bruno Gestor")
        self.assertEqual(enviado["valorInformado"], 80)
        self.assertIsNone(enviado["valorValidado"])
        self.assertIsNone(enviado["pontos"])
        self.assertEqual(enviado["historico"][0]["usuario"], "Ana")

        so_enviados = self.cliente.get(
            "/api/coleta/registros/",
            {"ano": 2026, "mes": 9, "status": "Enviado", "avaliado": self.us1.id},
        )
        self.assertEqual([item["indicadorCodigo"] for item in so_enviados.data], ["1"])

        de_fora = self.cliente.get("/api/coleta/registros/", {"ano": 2026, "mes": 9, "avaliado": self.us9.id})
        self.assertEqual(de_fora.status_code, 200)
        self.assertEqual(de_fora.data, [])

    def test_patch_e_envio_em_lote(self):
        self.cliente.force_authenticate(user=self.tecnico)
        lista = self.cliente.get("/api/coleta/registros/", {"ano": 2026, "mes": 9, "avaliado": self.us2.id})
        alvo = next(item for item in lista.data if item["indicadorCodigo"] == "2")

        gravado = self.cliente.patch(
            f"/api/coleta/registros/{alvo['id']}/",
            {"valor": 55, "observacoes": "planilha"},
            format="json",
        )
        self.assertEqual(gravado.status_code, 200)
        self.assertEqual(gravado.data["valorInformado"], 55)
        self.assertEqual(gravado.data["status"], "Rascunho")

        envio = self.cliente.post(
            "/api/coleta/registros/enviar/",
            {"ano": 2026, "mes": 9, "ids": [alvo["id"]]},
            format="json",
        )
        self.assertEqual(envio.status_code, 200)
        self.assertEqual(envio.data[0]["status"], "Enviado")

        bloqueado = self.cliente.patch(
            f"/api/coleta/registros/{alvo['id']}/",
            {"valor": 56},
            format="json",
        )
        self.assertEqual(bloqueado.status_code, 400)
        self.assertIn("status", bloqueado.data)

    def test_permissao_escopo_e_ciclo_na_api(self):
        self.cliente.force_authenticate(user=self.tecnico)
        self.cliente.get("/api/coleta/registros/", {"ano": 2026, "mes": 9})
        registro = self._registro(self.us1)
        services.listar(_request(self.tecnico_fora), 2026, 9)
        de_fora = self._registro(self.us9)

        self.cliente.force_authenticate(user=None)
        self.assertEqual(self.cliente.get("/api/coleta/registros/", {"ano": 2026, "mes": 9}).status_code, 403)

        self.cliente.force_authenticate(user=self.login_avaliado)
        recusado = self.cliente.patch(f"/api/coleta/registros/{registro.id}/", {"valor": 10}, format="json")
        self.assertEqual(recusado.status_code, 403)
        self.assertEqual(
            self.cliente.post("/api/coleta/registros/enviar/", {"ano": 2026, "mes": 9}, format="json").status_code,
            403,
        )

        self.cliente.force_authenticate(user=self.tecnico)
        self.assertEqual(
            self.cliente.patch(f"/api/coleta/registros/{de_fora.id}/", {"valor": 10}, format="json").status_code,
            404,
        )
        sem_valor = self.cliente.post(
            "/api/coleta/registros/enviar/",
            {"ano": 2026, "mes": 9, "ids": [registro.id]},
            format="json",
        )
        self.assertEqual(sem_valor.status_code, 400)
        registro.refresh_from_db()
        self.assertEqual(registro.status, StatusRegistro.RASCUNHO)

        apuracao.encerrar_ciclo(self.cam, 2026, 9)
        fechado = self.cliente.patch(f"/api/coleta/registros/{registro.id}/", {"valor": 10}, format="json")
        self.assertEqual(fechado.status_code, 400)
        self.assertIn("ciclo", fechado.data)
