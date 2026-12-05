"""CSV da remessa e exclusão de quem tem recurso aberto."""

from decimal import Decimal

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.exceptions import ValidationError
from django.test import TestCase
from rest_framework.test import APIClient

from apps.apuracao.calculo import calcular, homologar
from apps.apuracao.services import abrir_ciclo, encerrar_ciclo
from apps.auditoria.interface import consultar
from apps.cadastro.models import Avaliado, Distrito, Unidade
from apps.coleta.models import RegistroIndicador
from apps.normativa import services as normativa
from apps.pagamento.models import Remessa
from apps.recurso.interface import avaliados_com_recurso_aberto
from apps.recurso.models import Recurso

SENHA = "Senha-de-teste-123"
REMESSAS = "/api/pagamento/remessas/"
CABECALHO = "competencia;matricula;nome;cnes;unidade;pontuacao"


def _pessoa(username, papel):
    usuario = get_user_model().objects.create_user(username, password=SENHA)
    usuario.groups.add(Group.objects.get(name=papel))
    return usuario


class RemessaTests(TestCase):
    def setUp(self):
        self.configurador = _pessoa("diana", "Configurador")
        self.cam = _pessoa("camila", "CAM/SECOGE")
        self.ana_login = _pessoa("ana", "Avaliado")
        self.tecnico = _pessoa("tiago", "Técnico")

        self.d1 = Distrito.objects.create(nome="Distrito 1")
        self.d2 = Distrito.objects.create(nome="Distrito 2")
        self.u1 = Unidade.objects.create(nome="USF Centro", distrito=self.d1, tipo="USF", cnes="1111111")
        self.u2 = Unidade.objects.create(nome="USF Sul", distrito=self.d2, tipo="USF", cnes="3333333")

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
            {"indicador": self.indicador.id, "peso_portaria": "10", "meta": "10"},
        )
        normativa.cadastrar_competencia(
            self.configurador,
            {"normativa": self.documento.id, "ano": 2026, "mes": 9},
        )
        abrir_ciclo(self.cam, 2026, 9)
        encerrar_ciclo(self.cam, 2026, 9)
        self.ana = self._avaliado("Ana", "ana@exemplo.test", self.u1, self.d1, "1001", self.ana_login)
        self.bia = self._avaliado("Bia", "bia@exemplo.test", self.u1, self.d1, "1002", None)
        self.jose = self._avaliado("José", "jose@exemplo.test", self.u2, self.d2, "1003", None)
        for avaliado in (self.ana, self.bia, self.jose):
            self._lancar(avaliado)
        calcular(self.cam, 2026, 9)
        homologar(self.cam, 2026, 9)
        self.cliente = APIClient()

    def _avaliado(self, nome, email, unidade, distrito, matricula, usuario):
        return Avaliado.objects.create(
            nome=nome,
            email=email,
            matricula=matricula,
            perfil="gestor",
            unidade=unidade,
            distrito=distrito,
            usuario=usuario,
        )

    def _lancar(self, avaliado):
        return RegistroIndicador.objects.create(
            ano=2026,
            mes=9,
            avaliado_id=avaliado.id,
            avaliado_nome=avaliado.nome,
            unidade_id=avaliado.unidade_id,
            distrito_id=avaliado.distrito_id,
            indicador_id=self.indicador.id,
            indicador_codigo=self.indicador.codigo,
            indicador_nome=self.indicador.nome,
            valor=Decimal("10"),
            status="enviado",
        )

    def _gerar(self, usuario=None, ano=2026, mes=9):
        self.cliente.force_authenticate(user=usuario or self.cam)
        return self.cliente.post(REMESSAS, {"ano": ano, "mes": mes}, format="json")

    def test_csv_exclui_recurso_aberto_e_a_remessa_nao_e_editada(self):
        Recurso.objects.create(
            ano=2026,
            mes=9,
            avaliado_id=self.ana.id,
            avaliado_nome="Ana",
            indicador_id=self.indicador.id,
            indicador_codigo="1",
            indicador_nome="Cobertura",
            motivo="Discordo do valor.",
            apresentado_por_id=self.ana_login.pk,
        )
        self.assertEqual(avaliados_com_recurso_aberto(2026, 9), [self.ana.id])

        resposta = self._gerar()
        self.assertEqual(resposta.status_code, 200, resposta.content)
        self.assertIn("text/csv", resposta["Content-Type"])
        self.assertIn("utf-8", resposta["Content-Type"])
        self.assertIn('filename="remessa-2026-09.csv"', resposta["Content-Disposition"])
        self.assertIn("José".encode("utf-8"), resposta.content)
        self.assertNotIn("R$", resposta.content.decode("utf-8"))
        linhas = resposta.content.decode("utf-8").splitlines()
        self.assertEqual(
            linhas,
            [
                CABECALHO,
                "2026-09;1002;Bia;1111111;USF Centro;10.0",
                "2026-09;1003;José;3333333;USF Sul;10.0",
            ],
        )
        self.assertNotIn("1001", resposta.content.decode("utf-8"))

        primeira = Remessa.objects.get()
        self.assertEqual(primeira.quantidade_linhas, 2)
        self.assertEqual(primeira.quantidade_fora, 1)
        self.assertEqual(primeira.usuario_nome, "camila")
        self.assertEqual(primeira.arquivo, "remessa-2026-09.csv")
        with self.assertRaises(ValidationError):
            primeira.quantidade_linhas = 0
            primeira.save()
        primeira.refresh_from_db()
        self.assertEqual(primeira.quantidade_linhas, 2)

        historico = self.cliente.get(REMESSAS, {"ano": 2026, "mes": 9})
        self.assertEqual(historico.status_code, 200)
        self.assertEqual(len(historico.data), 1)
        self.assertEqual(historico.data[0]["quantidade_fora"], 1)
        rastro = [
            item
            for item in consultar(identificador="2026-09")
            if item.operacao == "gerar_remessa" and item.usuario_identificacao == "camila"
        ]
        self.assertEqual(len(rastro), 1)
        self.assertEqual(rastro[0].novo_valor, "2 linha(s); 1 fora")

        Recurso.objects.filter(avaliado_id=self.ana.id).update(status="indeferido")
        self.assertEqual(avaliados_com_recurso_aberto(2026, 9), [])
        de_novo = self._gerar()
        self.assertEqual(de_novo.status_code, 200, de_novo.content)
        self.assertEqual(
            de_novo.content.decode("utf-8").splitlines(),
            [
                CABECALHO,
                "2026-09;1001;Ana;1111111;USF Centro;10.0",
                "2026-09;1002;Bia;1111111;USF Centro;10.0",
                "2026-09;1003;José;3333333;USF Sul;10.0",
            ],
        )
        primeira.refresh_from_db()
        self.assertEqual(primeira.quantidade_linhas, 2)
        self.assertEqual(primeira.quantidade_fora, 1)
        self.assertEqual(Remessa.objects.count(), 2)
        self.assertEqual(self.cliente.put(REMESSAS, {"ano": 2026, "mes": 9}, format="json").status_code, 405)

    def test_permissoes_e_competencia_nao_publicada(self):
        for usuario in (self.ana_login, self.tecnico, self.configurador):
            self.cliente.force_authenticate(user=usuario)
            self.assertEqual(self.cliente.post(REMESSAS, {"ano": 2026, "mes": 9}, format="json").status_code, 403)
            self.assertEqual(self.cliente.get(REMESSAS, {"ano": 2026, "mes": 9}).status_code, 403)

        sem_login = APIClient().get(REMESSAS, {"ano": 2026, "mes": 9})
        self.assertIn(sem_login.status_code, (401, 403))

        nao_publicada = self._gerar(mes=8)
        self.assertEqual(nao_publicada.status_code, 400)
        self.assertIn("publicada", nao_publicada.content.decode())
        self.assertFalse(Remessa.objects.exists())
        self.assertFalse(any(item.operacao == "gerar_remessa" for item in consultar()))
