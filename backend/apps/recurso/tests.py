"""Prazo, duplicidade, escopo, permissão e julgamento do recurso."""

from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from apps.apuracao.calculo import calcular, consultar_resumo, homologar
from apps.apuracao.interface import resultado_do_avaliado
from apps.apuracao.models import Homologacao
from apps.apuracao.services import abrir_ciclo, encerrar_ciclo
from apps.auditoria.interface import consultar
from apps.cadastro.models import Avaliado, Distrito, Unidade
from apps.coleta.models import RegistroIndicador
from apps.normativa import services as normativa
from apps.recurso.interface import avaliados_com_recurso_aberto
from apps.recurso.models import Recurso

SENHA = "Senha-de-teste-123"
RECURSOS = "/api/recurso/recursos/"


def _pessoa(username, papel):
    usuario = get_user_model().objects.create_user(username, password=SENHA)
    usuario.groups.add(Group.objects.get(name=papel))
    return usuario


class RecursoTests(TestCase):
    def setUp(self):
        self.configurador = _pessoa("diana", "Configurador")
        self.cam = _pessoa("camila", "CAM/SECOGE")
        self.ana_login = _pessoa("ana", "Avaliado")
        self.bia_login = _pessoa("bia", "Avaliado")
        self.tecnico = _pessoa("tiago", "Técnico")

        self.d1 = Distrito.objects.create(nome="Distrito 1")
        self.u1 = Unidade.objects.create(nome="USF Centro", distrito=self.d1, tipo="USF", cnes="1111111")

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
        self.ana = self._avaliado("Ana", "ana@exemplo.test", self.ana_login)
        self.bia = self._avaliado("Bia", "bia@exemplo.test", self.bia_login)
        self._lancar(self.ana, "0")
        self._lancar(self.bia, "10")
        calcular(self.cam, 2026, 9)
        homologar(self.cam, 2026, 9)
        self.cliente = APIClient()

    def _avaliado(self, nome, email, usuario):
        return Avaliado.objects.create(
            nome=nome,
            email=email,
            perfil="gestor",
            unidade=self.u1,
            distrito=self.d1,
            usuario=usuario,
        )

    def _lancar(self, avaliado, valor):
        return RegistroIndicador.objects.create(
            ano=2026,
            mes=9,
            avaliado_id=avaliado.id,
            avaliado_nome=avaliado.nome,
            unidade_id=self.u1.id,
            distrito_id=self.d1.id,
            indicador_id=self.indicador.id,
            indicador_codigo=self.indicador.codigo,
            indicador_nome=self.indicador.nome,
            valor=valor,
            status="enviado",
        )

    def _publicada_ha(self, dias):
        agora = timezone.localtime()
        item = Homologacao.objects.get(ano=2026, mes=9)
        item.publicada_em = (agora - timedelta(days=dias)).replace(
            hour=12,
            minute=0,
            second=0,
            microsecond=0,
        )
        item.save(update_fields=["publicada_em"])

    def _apresentar(self, usuario, **extra):
        self.cliente.force_authenticate(user=usuario)
        corpo = {
            "ano": 2026,
            "mes": 9,
            "indicador_id": self.indicador.id,
            "motivo": "O valor lançado não confere com a produção.",
        }
        corpo.update(extra)
        return self.cliente.post(RECURSOS, corpo, format="json")

    def _julgar(self, recurso_id, **extra):
        self.cliente.force_authenticate(user=self.cam)
        corpo = {"decisao": "deferido", "justificativa": "Valor comprovado.", "valor_corrigido": "10"}
        corpo.update(extra)
        return self.cliente.post(f"{RECURSOS}{recurso_id}/julgar/", corpo, format="json")

    def _nota_de(self, grupo, campo, identificador):
        resumo = consultar_resumo(2026, 9)
        return next(item["nota"] for item in resumo[grupo] if item[campo] == identificador)

    def _nota_unidade(self):
        return self._nota_de("unidades", "unidade_id", self.u1.id)

    def _nota_distrito(self):
        return self._nota_de("distritos", "distrito_id", self.d1.id)

    def test_prazo_de_cinco_dias_corridos(self):
        self.cliente.force_authenticate(user=self.ana_login)
        nao_publicada = self.cliente.post(
            RECURSOS,
            {"ano": 2026, "mes": 8, "indicador_id": self.indicador.id, "motivo": "Fora"},
            format="json",
        )
        self.assertEqual(nao_publicada.status_code, 400)
        self.assertIn("publicada", nao_publicada.content.decode())

        self._publicada_ha(6)
        fora = self._apresentar(self.ana_login)
        self.assertEqual(fora.status_code, 400)
        self.assertIn("prazo", fora.content.decode().casefold())
        self.assertIn("5 dias", fora.content.decode())
        self.assertFalse(Recurso.objects.exists())
        self.assertFalse(any(item.operacao == "apresentar_recurso" for item in consultar()))

        self._publicada_ha(5)
        no_limite = self._apresentar(self.ana_login)
        self.assertEqual(no_limite.status_code, 201, no_limite.content)

    def test_um_recurso_por_avaliado_indicador_e_competencia(self):
        vazio = self._apresentar(self.ana_login, motivo="  ")
        self.assertEqual(vazio.status_code, 400)
        self.assertIn("motivo", vazio.content.decode())

        primeiro = self._apresentar(self.ana_login)
        self.assertEqual(primeiro.status_code, 201, primeiro.content)
        segundo = self._apresentar(self.ana_login, motivo="Outro motivo")
        self.assertEqual(segundo.status_code, 400)
        self.assertIn("Já existe", segundo.content.decode())
        self.assertEqual(Recurso.objects.filter(avaliado_id=self.ana.id).count(), 1)

        da_bia = self._apresentar(self.bia_login)
        self.assertEqual(da_bia.status_code, 201, da_bia.content)
        self.assertEqual(Recurso.objects.count(), 2)

    def test_so_contesta_indicador_do_proprio_resultado(self):
        self.cliente.force_authenticate(user=self.ana_login)
        alheio = self.cliente.post(
            RECURSOS,
            {
                "ano": 2026,
                "mes": 9,
                "indicador_id": 99999,
                "avaliado_id": self.bia.id,
                "motivo": "Quero o indicador da Bia",
            },
            format="json",
        )
        self.assertEqual(alheio.status_code, 400)
        self.assertIn("não faz parte", alheio.content.decode())
        self.assertFalse(Recurso.objects.exists())

        proprio = self._apresentar(self.ana_login, avaliado_id=self.bia.id)
        self.assertEqual(proprio.status_code, 201, proprio.content)
        self.assertEqual(proprio.data["avaliado_id"], self.ana.id)
        self.assertEqual(Recurso.objects.get().avaliado_id, self.ana.id)
        self.assertFalse(Recurso.objects.filter(avaliado_id=self.bia.id).exists())

    def test_permissoes_e_visibilidade(self):
        for usuario in (self.tecnico, self.cam, self.configurador):
            resposta = self._apresentar(usuario)
            self.assertEqual(resposta.status_code, 403, usuario.username)

        sem_login = APIClient().post(
            RECURSOS,
            {"ano": 2026, "mes": 9, "indicador_id": self.indicador.id, "motivo": "Oi"},
            format="json",
        )
        self.assertIn(sem_login.status_code, (401, 403))

        self._apresentar(self.ana_login)
        self._apresentar(self.bia_login)

        self.cliente.force_authenticate(user=self.ana_login)
        julgar = self.cliente.post(
            f"{RECURSOS}{Recurso.objects.get(avaliado_id=self.ana.id).pk}/julgar/",
            {"decisao": "indeferido", "justificativa": "Não"},
            format="json",
        )
        self.assertEqual(julgar.status_code, 403)

        meus = self.cliente.get(RECURSOS, {"ano": 2026, "mes": 9})
        self.assertEqual(meus.status_code, 200)
        self.assertEqual([item["avaliado_id"] for item in meus.data], [self.ana.id])
        self.assertNotIn(self.bia.nome, meus.content.decode())

        self.cliente.force_authenticate(user=self.cam)
        todos = self.cliente.get(RECURSOS, {"ano": 2026, "mes": 9, "status": "aberto"})
        self.assertEqual(todos.status_code, 200)
        self.assertEqual(
            {item["avaliado_id"] for item in todos.data},
            {self.ana.id, self.bia.id},
        )
        self.assertEqual(self.cliente.get(RECURSOS, {"ano": 2026, "mes": 9, "status": "deferido"}).data, [])
        inexistente = self.cliente.post(
            f"{RECURSOS}999/julgar/",
            {"decisao": "indeferido", "justificativa": "Não"},
            format="json",
        )
        self.assertEqual(inexistente.status_code, 404)

        self.cliente.force_authenticate(user=self.tecnico)
        self.assertEqual(self.cliente.get(RECURSOS, {"ano": 2026, "mes": 9}).status_code, 403)

    def test_deferimento_recalcula_nota_e_media(self):
        self.assertEqual(resultado_do_avaliado(self.ana.id, 2026, 9).nota, Decimal("0.0"))
        self.assertEqual(self._nota_unidade(), "5.0")
        self.assertEqual(self._nota_distrito(), "5.0")
        apresentado = self._apresentar(self.ana_login)
        self.assertEqual(apresentado.status_code, 201, apresentado.content)
        recurso_id = apresentado.data["id"]

        sem_valor = self._julgar(recurso_id, valor_corrigido="")
        self.assertEqual(sem_valor.status_code, 400)
        self.assertIn("valor corrigido", sem_valor.content.decode().casefold())
        self.assertEqual(Recurso.objects.get(pk=recurso_id).status, "aberto")
        self.assertEqual(resultado_do_avaliado(self.ana.id, 2026, 9).nota, Decimal("0.0"))

        julgado = self._julgar(recurso_id)
        self.assertEqual(julgado.status_code, 200, julgado.content)
        self.assertEqual(julgado.data["status"], "deferido")
        self.assertEqual(julgado.data["valor_corrigido"], "10.00")

        recalculado = resultado_do_avaliado(self.ana.id, 2026, 9)
        self.assertEqual(recalculado.nota, Decimal("10.0"))
        self.assertTrue(recalculado.publicado)
        self.assertEqual(resultado_do_avaliado(self.bia.id, 2026, 9).nota, Decimal("10.0"))
        self.assertEqual(self._nota_unidade(), "10.0")
        self.assertEqual(self._nota_distrito(), "10.0")
        self.assertEqual(
            RegistroIndicador.objects.get(avaliado_id=self.ana.id, indicador_id=self.indicador.id).valor,
            Decimal("10.00"),
        )
        self.assertNotIn(self.ana.id, avaliados_com_recurso_aberto(2026, 9))

        de_novo = self._julgar(recurso_id, valor_corrigido="0")
        self.assertEqual(de_novo.status_code, 400)
        self.assertIn("já foi julgado", de_novo.content.decode())
        self.assertEqual(resultado_do_avaliado(self.ana.id, 2026, 9).nota, Decimal("10.0"))

        operacoes = [item.operacao for item in consultar()]
        self.assertIn("apresentar_recurso", operacoes)
        self.assertIn("julgar_recurso", operacoes)
        self.assertIn("recalcular_avaliado", operacoes)
        julgamento = next(item for item in consultar(entidade="recurso") if item.operacao == "julgar_recurso")
        self.assertEqual(julgamento.usuario_identificacao, "camila")
        self.assertIn("deferido", julgamento.novo_valor)

    def test_indeferimento_nao_altera_o_resultado(self):
        apresentado = self._apresentar(self.ana_login)
        julgado = self._julgar(
            apresentado.data["id"],
            decisao="indeferido",
            justificativa="O lançamento está correto.",
            valor_corrigido="99",
        )
        self.assertEqual(julgado.status_code, 200, julgado.content)
        self.assertEqual(julgado.data["status"], "indeferido")
        self.assertIsNone(julgado.data["valor_corrigido"])
        self.assertEqual(julgado.data["justificativa"], "O lançamento está correto.")
        self.assertEqual(resultado_do_avaliado(self.ana.id, 2026, 9).nota, Decimal("0.0"))
        self.assertEqual(resultado_do_avaliado(self.bia.id, 2026, 9).nota, Decimal("10.0"))
        self.assertEqual(self._nota_unidade(), "5.0")
        self.assertEqual(self._nota_distrito(), "5.0")
        self.assertEqual(
            RegistroIndicador.objects.get(avaliado_id=self.ana.id).valor,
            Decimal("0"),
        )
        self.assertNotIn(self.ana.id, avaliados_com_recurso_aberto(2026, 9))
        self.assertFalse(any(item.operacao == "recalcular_avaliado" for item in consultar()))
        self.assertTrue(any(item.operacao == "julgar_recurso" for item in consultar(entidade="recurso")))
