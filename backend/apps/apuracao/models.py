"""Ciclo de avaliação de uma competência.

A competência (o mês amarrado à normativa) fica no app normativa. Aqui não há
chave estrangeira entre apps: o ciclo aponta o mês só por ano e mês. Abrir o
ciclo exige que normativa.interface confirme a competência. Encerrar é desta
apuração (permissão acesso.encerrar_ciclo).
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
