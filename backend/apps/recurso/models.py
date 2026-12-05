"""Recurso de um avaliado sobre um indicador do próprio resultado.

Não há chave estrangeira para cadastro, normativa, apuração ou acesso. A
competência é ano e mês, o avaliado é o id do cadastro e o indicador é o id
da normativa. Cabe um recurso por avaliado, indicador e competência, com um
único julgamento.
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


class StatusRecurso(models.TextChoices):
    ABERTO = "aberto", "Aberto"
    DEFERIDO = "deferido", "Deferido"
    INDEFERIDO = "indeferido", "Indeferido"


class Recurso(models.Model):
    """Contestação de um indicador do resultado publicado do próprio avaliado."""

    ano = models.PositiveSmallIntegerField(validators=_VALIDADOR_ANO)
    mes = models.PositiveSmallIntegerField(validators=_VALIDADOR_MES)
    avaliado_id = models.CharField(max_length=40)
    avaliado_nome = models.CharField(max_length=200, blank=True)
    indicador_id = models.PositiveIntegerField()
    indicador_codigo = models.CharField(max_length=40)
    indicador_nome = models.CharField(max_length=500)
    motivo = models.TextField()
    status = models.CharField(
        max_length=16,
        choices=StatusRecurso.choices,
        default=StatusRecurso.ABERTO,
    )
    valor_original = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    valor_corrigido = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    justificativa = models.TextField(blank=True)
    apresentado_em = models.DateTimeField(auto_now_add=True)
    apresentado_por_id = models.PositiveIntegerField(null=True, blank=True)
    julgado_em = models.DateTimeField(null=True, blank=True)
    julgado_por_id = models.PositiveIntegerField(null=True, blank=True)

    class Meta:
        verbose_name = "recurso"
        verbose_name_plural = "recursos"
        ordering = ["-apresentado_em", "-id"]
        constraints = [
            models.UniqueConstraint(
                fields=["ano", "mes", "avaliado_id", "indicador_id"],
                name="recurso_unico_avaliado_indicador",
            ),
        ]
        indexes = [
            models.Index(fields=["ano", "mes", "status"], name="recurso_ano_mes_status_idx"),
        ]

    def __str__(self):
        return f"{self.avaliado_id} {self.indicador_codigo} {self.mes:02d}/{self.ano} ({self.status})"
