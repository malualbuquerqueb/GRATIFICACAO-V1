"""Ciclo de avaliação e resultado calculado de uma competência.

A competência (o mês amarrado à normativa) fica no app normativa. Aqui não há
chave estrangeira entre apps: o ciclo aponta o mês só por ano e mês. Abrir o
ciclo exige que normativa.interface confirme a competência. Encerrar é desta
apuração (permissão acesso.encerrar_ciclo).

O resultado é por avaliado e, dentro dele, por indicador. A nota do avaliado
soma os indicadores de primeiro nível. Unidade e distrito não são gravados
como média: a consulta recalcula a média das notas dos avaliados. A
homologação é da competência inteira e, ao concluir, a competência fica
publicada — a publicação automática mora aqui para não criar ciclo com o app
publicacao, que vai ler estes resultados.
"""

from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

_VALIDADOR_ANO = [
    MinValueValidator(2000, message="Informe um ano entre 2000 e 2100."),
    MaxValueValidator(2100, message="Informe um ano entre 2000 e 2100."),
]
_VALIDADOR_MES = [
    MinValueValidator(1, message="O mês fica entre 1 e 12."),
    MaxValueValidator(12, message="O mês fica entre 1 e 12."),
]


class StatusCiclo(models.TextChoices):
    ABERTO = "aberto", "Aberto"
    ENCERRADO = "encerrado", "Encerrado"


class Ciclo(models.Model):
    """Um ciclo por competência (ano e mês), aberto ou encerrado."""

    ano = models.PositiveSmallIntegerField(validators=_VALIDADOR_ANO)
    mes = models.PositiveSmallIntegerField(validators=_VALIDADOR_MES)
    status = models.CharField(
        max_length=16,
        choices=StatusCiclo.choices,
        default=StatusCiclo.ABERTO,
    )
    aberto_em = models.DateTimeField(auto_now_add=True)
    encerrado_em = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "ciclo de avaliação"
        verbose_name_plural = "ciclos de avaliação"
        ordering = ["-ano", "-mes"]
        constraints = [
            models.UniqueConstraint(fields=["ano", "mes"], name="ciclo_unico_por_competencia"),
        ]

    def __str__(self):
        return f"{self.mes:02d}/{self.ano} ({self.get_status_display()})"


class SituacaoApuracao(models.TextChoices):
    CALCULADA = "calculada", "Calculada"
    PUBLICADA = "publicada", "Publicada"


class Homologacao(models.Model):
    """Homologação da competência. Publicar é consequência, não uma ação à parte."""

    ano = models.PositiveSmallIntegerField(validators=_VALIDADOR_ANO)
    mes = models.PositiveSmallIntegerField(validators=_VALIDADOR_MES)
    situacao = models.CharField(
        max_length=16,
        choices=SituacaoApuracao.choices,
        default=SituacaoApuracao.CALCULADA,
    )
    calculada_em = models.DateTimeField()
    homologada_em = models.DateTimeField(null=True, blank=True)
    publicada_em = models.DateTimeField(null=True, blank=True)
    confirmou_zerados = models.BooleanField(default=False)
    usuario_id = models.PositiveIntegerField(null=True, blank=True)

    class Meta:
        verbose_name = "homologação"
        verbose_name_plural = "homologações"
        ordering = ["-ano", "-mes"]
        constraints = [
            models.UniqueConstraint(fields=["ano", "mes"], name="homologacao_unica"),
        ]

    def __str__(self):
        return f"{self.mes:02d}/{self.ano} ({self.get_situacao_display()})"


class ResultadoAvaliado(models.Model):
    """Nota do avaliado na competência: soma dos indicadores de primeiro nível."""

    ano = models.PositiveSmallIntegerField(validators=_VALIDADOR_ANO)
    mes = models.PositiveSmallIntegerField(validators=_VALIDADOR_MES)
    avaliado_id = models.CharField(max_length=40)
    avaliado_nome = models.CharField(max_length=200, blank=True)
    unidade_id = models.CharField(max_length=40, blank=True)
    distrito_id = models.CharField(max_length=40, blank=True)
    nota = models.DecimalField(max_digits=8, decimal_places=1)
    calculado_em = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "resultado do avaliado"
        verbose_name_plural = "resultados dos avaliados"
        ordering = ["avaliado_id"]
        constraints = [
            models.UniqueConstraint(
                fields=["ano", "mes", "avaliado_id"],
                name="resultado_avaliado_unico",
            ),
        ]
        indexes = [
            models.Index(fields=["ano", "mes"], name="resultado_ano_mes_idx"),
        ]

    def __str__(self):
        return f"{self.avaliado_id} {self.mes:02d}/{self.ano}: {self.nota}"


class ResultadoIndicador(models.Model):
    """Pontos de um indicador para um avaliado. Pendência de zerar ainda não entra na nota."""

    resultado = models.ForeignKey(
        ResultadoAvaliado,
        on_delete=models.CASCADE,
        related_name="indicadores",
    )
    indicador_id = models.PositiveIntegerField()
    indicador_codigo = models.CharField(max_length=40)
    indicador_nome = models.CharField(max_length=500)
    nivel = models.CharField(max_length=20, blank=True)
    forma_calculo = models.CharField(max_length=32, blank=True)
    regra = models.TextField(blank=True)
    valor = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    meta = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    peso_vigente = models.DecimalField(max_digits=5, decimal_places=2)
    nota = models.DecimalField(max_digits=8, decimal_places=1, null=True, blank=True)
    pontos = models.DecimalField(max_digits=8, decimal_places=1, null=True, blank=True)
    pendente_zerar = models.BooleanField(default=False)
    zerado = models.BooleanField(default=False)
    motivo = models.CharField(max_length=40, blank=True)

    class Meta:
        verbose_name = "resultado do indicador"
        verbose_name_plural = "resultados dos indicadores"
        ordering = ["indicador_codigo", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["resultado", "indicador_id"],
                name="resultado_indicador_unico",
            ),
        ]

    def __str__(self):
        return f"{self.indicador_codigo} {self.resultado_id}"
