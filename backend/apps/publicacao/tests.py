"""Consulta da própria pontuação e CSV dos resultados publicados."""

from decimal import Decimal

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.test import TestCase
from rest_framework.test import APIClient

from apps.apuracao.calculo import calcular, homologar
from apps.apuracao.interface import resultado_do_avaliado
from apps.apuracao.services import abrir_ciclo, encerrar_ciclo
from apps.auditoria.interface import consultar
from apps.cadastro.models import Avaliado, Distrito, Unidade
from apps.coleta.models import RegistroIndicador
from apps.normativa import services as normativa

SENHA = "Senha-de-teste-123"
CONSULTA = "/api/publicacao/minha-pontuacao/"
EXPORTAR = "/api/publicacao/exportar/"
COMPETENCIAS = "/api/publicacao/competencias/"
CABECALHO = "avaliado;unidade;distrito;indicador;valor;meta;pontos;nota final"


def _pessoa(username, papel):
    usuario = get_user_model().objects.create_user(username, password=SENHA)
    usuario.groups.add(Group.objects.get(name=papel))
    return usuario


class ConsultaPublicacaoTests(TestCase):
    def setUp(self):
        self.configurador = _pessoa("diana", "Configurador")
        self.cam = _pessoa("camila", "CAM/SECOGE")
        self.ana_login = _pessoa("ana", "Avaliado")
        self.bia_login = _pessoa("bia", "Avaliado")
        self.tecnico = _pessoa("tiago", "Técnico")
        self.tecnico_sul = _pessoa("sueli", "Técnico")
        self.tecnico_sem_escopo = _pessoa("nando", "Técnico")
        self.avulso = _pessoa("avulso", "Avaliado")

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
        self.indicador = self._indicador()
        self.ana = self._avaliado("Ana", "ana@exemplo.test", self.u1, self.d1, self.ana_login)
        self.bia = self._avaliado("Bia", "bia@exemplo.test", self.u1, self.d1, self.bia_login)
        self.caio = self._avaliado("Caio", "caio@exemplo.test", self.u2, self.d1, None)
        self.eva = self._avaliado("Eva", "eva@exemplo.test", self.u9, self.d2, None)
        self.jose = self._avaliado("José", "jose@exemplo.test", self.u9, self.d2, None)
        self._avaliado("Técnico Centro", "tecnico.centro@exemplo.test", self.u1, self.d1, self.tecnico)
        Avaliado.objects.create(
            nome="Técnico Sul",
            email="tecnico.sul@exemplo.test",
            perfil="coordenador",
            distrito=self.d2,
            usuario=self.tecnico_sul,
        )

        for mes in (8, 9):
            normativa.cadastrar_competencia(
                self.configurador,
                {"normativa": self.documento.id, "ano": 2026, "mes": mes},
            )
            abrir_ciclo(self.cam, 2026, mes)
            encerrar_ciclo(self.cam, 2026, mes)

        for avaliado, valor in (
            (self.ana, "10"),
            (self.bia, "0"),
            (self.caio, "10"),
            (self.eva, "10"),
            (self.jose, "10"),
        ):
            self._lancar(avaliado, valor, 9)
        self._lancar(self.ana, "10", 8)

        calcular(self.cam, 2026, 8)
        calcular(self.cam, 2026, 9)
        homologar(self.cam, 2026, 9)
        self.cliente = APIClient()

    def _indicador(self):
        indicador = normativa.cadastrar_indicador(
            self.configurador,
            {
                "normativa": self.documento.id,
                "codigo": "1",
                "nome": "Cobertura",
                "forma_calculo": "proporcao",
                "nivel": "indicador",
            },
        )
        normativa.configurar_regra(
            self.configurador,
            {"indicador": indicador.id, "peso_portaria": "10", "meta": "10"},
        )
        return indicador

    def _avaliado(self, nome, email, unidade, distrito, usuario):
        return Avaliado.objects.create(
            nome=nome,
            email=email,
            perfil="gestor",
            unidade=unidade,
            distrito=distrito,
            usuario=usuario,
        )

    def _lancar(self, avaliado, valor, mes):
        return RegistroIndicador.objects.create(
            ano=2026,
            mes=mes,
            avaliado_id=avaliado.id,
            avaliado_nome=avaliado.nome,
            unidade_id=avaliado.unidade_id or "",
            distrito_id=avaliado.distrito_id or "",
            indicador_id=self.indicador.id,
            indicador_codigo=self.indicador.codigo,
            indicador_nome=self.indicador.nome,
            valor=valor,
            status="enviado",
        )

    def _csv(self, usuario, ano=2026, mes=9):
        self.cliente.force_authenticate(user=usuario)
        resposta = self.cliente.get(EXPORTAR, {"ano": ano, "mes": mes})
        self.assertEqual(resposta.status_code, 200, resposta.content)
        return resposta, resposta.content.decode("utf-8").splitlines()

    def test_avaliado_ve_so_a_propria_nota_com_medias(self):
        self.cliente.force_authenticate(user=self.ana_login)

        invalida = self.cliente.get(CONSULTA, {"ano": "abc", "mes": 9})
        self.assertEqual(invalida.status_code, 400)

        resposta = self.cliente.get(CONSULTA, {"ano": 2026, "mes": 9})

        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(
            set(resposta.data),
            {
                "ano",
                "mes",
                "avaliado_id",
                "avaliado_nome",
                "nota",
                "unidade_id",
                "distrito_id",
                "nota_unidade",
                "nota_distrito",
                "indicadores",
            },
        )
        self.assertEqual(resposta.data["avaliado_id"], self.ana.id)
        self.assertEqual(resposta.data["avaliado_nome"], "Ana")
        self.assertEqual(resposta.data["nota"], "10.0")
        self.assertEqual(resposta.data["unidade_id"], self.u1.id)
        self.assertEqual(resposta.data["nota_unidade"], "5.0")
        self.assertEqual(resposta.data["nota_distrito"], "6.7")
        self.assertEqual(len(resposta.data["indicadores"]), 1)
        indicador = resposta.data["indicadores"][0]
        self.assertEqual(
            set(indicador),
            {
                "indicador_codigo",
                "indicador_nome",
                "forma_calculo",
                "regra",
                "valor",
                "meta",
                "peso",
                "pontos",
            },
        )
        self.assertEqual(indicador["indicador_nome"], "Cobertura")
        self.assertEqual(indicador["forma_calculo"], "proporcao")
        self.assertIn("mínimo", indicador["regra"])
        self.assertEqual(indicador["valor"], "10.00")
        self.assertEqual(indicador["meta"], "10.00")
        self.assertEqual(indicador["peso"], "10.00")
        self.assertEqual(indicador["pontos"], "10.0")
        corpo = resposta.content.decode()
        for trecho in (self.bia.id, self.bia.nome, self.caio.nome, self.eva.nome, self.jose.nome, self.u2.id, self.d2.id):
            self.assertNotIn(trecho, corpo)

        self.cliente.force_authenticate(user=self.bia_login)
        da_bia = self.cliente.get(CONSULTA, {"ano": 2026, "mes": 9})
        self.assertEqual(da_bia.status_code, 200)
        self.assertEqual(da_bia.data["avaliado_nome"], "Bia")
        self.assertEqual(da_bia.data["nota"], "0.0")
        self.assertEqual(da_bia.data["nota_unidade"], "5.0")
        self.assertNotIn(self.ana.id, da_bia.content.decode())
        self.assertNotIn(self.ana.nome, da_bia.content.decode())

        self.cliente.force_authenticate(user=self.avulso)
        sem_pessoa = self.cliente.get(CONSULTA, {"ano": 2026, "mes": 9})
        self.assertEqual(sem_pessoa.status_code, 404)
        self.assertNotIn("Cobertura", sem_pessoa.content.decode())

    def test_competencia_nao_publicada_fica_de_fora(self):
        oculto = resultado_do_avaliado(self.ana.id, 2026, 8)
        self.assertIsNotNone(oculto)
        self.assertFalse(oculto.publicado)
        self.assertEqual(oculto.nota, Decimal("10.0"))

        self.cliente.force_authenticate(user=self.ana_login)
        lista = self.cliente.get(COMPETENCIAS)
        self.assertEqual(lista.status_code, 200)
        self.assertEqual([(item["ano"], item["mes"]) for item in lista.data], [(2026, 9)])
        self.assertEqual(lista.data[0]["label"], "Setembro/2026")

        resposta = self.cliente.get(CONSULTA, {"ano": 2026, "mes": 8})
        self.assertEqual(resposta.status_code, 404)
        self.assertNotIn("Cobertura", resposta.content.decode())
        self.assertNotIn("10.0", resposta.content.decode())

        self.cliente.force_authenticate(user=self.cam)
        exportar = self.cliente.get(EXPORTAR, {"ano": 2026, "mes": 8})
        self.assertEqual(exportar.status_code, 404)
        self.assertNotIn("nota final", exportar.content.decode())
        self.assertFalse(
            any(item.operacao == "exportar_csv" for item in consultar(identificador="2026-08"))
        )

    def test_sem_permissao_nao_consulta_nem_exporta(self):
        for caminho, params in (
            (CONSULTA, {"ano": 2026, "mes": 9}),
            (EXPORTAR, {"ano": 2026, "mes": 9}),
            (COMPETENCIAS, None),
        ):
            resposta = self.cliente.get(caminho, params)
            # Com autenticação por sessão, o DRF responde 403 (e não 401) a quem não está logado.
            self.assertIn(resposta.status_code, (401, 403), caminho)

        for usuario in (self.configurador, self.tecnico, self.cam):
            self.cliente.force_authenticate(user=usuario)
            resposta = self.cliente.get(CONSULTA, {"ano": 2026, "mes": 9})
            self.assertEqual(resposta.status_code, 403, usuario.username)

        self.cliente.force_authenticate(user=self.ana_login)
        self.assertEqual(self.cliente.get(EXPORTAR, {"ano": 2026, "mes": 9}).status_code, 403)
        self.assertFalse(
            any(item.operacao == "exportar_csv" for item in consultar(identificador="2026-09"))
        )

    def test_csv_respeita_o_escopo_o_conteudo_e_a_auditoria(self):
        resposta, linhas = self._csv(self.cam)

        self.assertIn("text/csv", resposta["Content-Type"])
        self.assertIn("utf-8", resposta["Content-Type"])
        self.assertIn('filename="resultados-2026-09.csv"', resposta["Content-Disposition"])
        self.assertIn("José".encode("utf-8"), resposta.content)
        self.assertEqual(linhas[0], CABECALHO)
        self.assertEqual(
            linhas[1:],
            [
                "Ana;USF Centro;Distrito 1;Cobertura;10.00;10.00;10.0;10.0",
                "Bia;USF Centro;Distrito 1;Cobertura;0.00;10.00;0.0;0.0",
                "Caio;UBT Norte;Distrito 1;Cobertura;10.00;10.00;10.0;10.0",
                "Eva;USF Sul;Distrito 2;Cobertura;10.00;10.00;10.0;10.0",
                "José;USF Sul;Distrito 2;Cobertura;10.00;10.00;10.0;10.0",
            ],
        )
        do_cam = [
            item
            for item in consultar(identificador="2026-09")
            if item.operacao == "exportar_csv" and item.usuario_identificacao == "camila"
        ]
        self.assertEqual(len(do_cam), 1)
        self.assertEqual(do_cam[0].novo_valor, "5 linha(s)")

        _, da_unidade = self._csv(self.tecnico)
        self.assertEqual(
            da_unidade,
            [
                CABECALHO,
                "Ana;USF Centro;Distrito 1;Cobertura;10.00;10.00;10.0;10.0",
                "Bia;USF Centro;Distrito 1;Cobertura;0.00;10.00;0.0;0.0",
            ],
        )
        self.assertNotIn("José", "\n".join(da_unidade))
        self.assertNotIn("UBT Norte", "\n".join(da_unidade))

        _, do_distrito = self._csv(self.tecnico_sul)
        self.assertEqual(
            do_distrito,
            [
                CABECALHO,
                "Eva;USF Sul;Distrito 2;Cobertura;10.00;10.00;10.0;10.0",
                "José;USF Sul;Distrito 2;Cobertura;10.00;10.00;10.0;10.0",
            ],
        )

        _, vazio = self._csv(self.tecnico_sem_escopo)
        self.assertEqual(vazio, [CABECALHO])
        do_nando = [
            item
            for item in consultar(identificador="2026-09")
            if item.operacao == "exportar_csv" and item.usuario_identificacao == "nando"
        ]
        self.assertEqual(len(do_nando), 1)
        self.assertEqual(do_nando[0].novo_valor, "0 linha(s)")