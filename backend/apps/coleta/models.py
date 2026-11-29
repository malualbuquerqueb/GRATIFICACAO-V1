"""Lançamento do resultado de um indicador para um avaliado, numa competência.

Não há chave estrangeira para normativa, cadastro ou acesso. A competência é
ano e mês, o avaliado é o id do cadastro, e o indicador é o id da normativa.
O histórico das alterações fica neste app.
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
_VALIDADOR_VALOR = [MinValueValidator(0, message="O valor não pode ser negativo.")]


class StatusRegistro(models.TextChoices):
    RASCUNHO = "rascunho", "Rascunho"
    ENVIADO = "enviado", "Enviado"


class RegistroIndicador(models.Model):
    """Um lançamento por competência, avaliado e indicador."""

    ano = models.PositiveSmallIntegerField(validators=_VALIDADOR_ANO)
    mes = models.PositiveSmallIntegerField(validators=_VALIDADOR_MES)
    avaliado_id = models.CharField(max_length=40)
    avaliado_nome = models.CharField(max_length=200, blank=True)
    unidade_id = models.CharField(max_length=40, blank=True)
    distrito_id = models.CharField(max_length=40, blank=True)
    indicador_id = models.PositiveIntegerField()
    indicador_codigo = models.CharField(max_length=40)
    indicador_nome = models.CharField(max_length=500)
    meta = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    valor = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        null=True,
        blank=True,
        validators=_VALIDADOR_VALOR,
    )
    observacoes = models.TextField(blank=True)
    status = models.CharField(
        max_length=16,
        choices=StatusRegistro.choices,
        default=StatusRegistro.RASCUNHO,
    )
    responsavel_id = models.PositiveIntegerField(null=True, blank=True)
    responsavel_nome = models.CharField(max_length=200, blank=True)
    criado_em = models.DateTimeField(auto_now_add=True)
    atualizado_em = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "registro de indicador"
        verbose_name_plural = "registros de indicador"
        ordering = ["-ano", "-mes", "avaliado_id", "indicador_codigo"]
        constraints = [
            models.UniqueConstraint(
                fields=["ano", "mes", "avaliado_id", "indicador_id"],
                name="coleta_registro_unico",
            ),
        ]
        indexes = [
            models.Index(fields=["ano", "mes", "status"], name="coleta_ano_mes_status_idx"),
        ]

    def __str__(self):
        return f"{self.indicador_codigo} {self.avaliado_id} {self.mes:02d}/{self.ano}"


class HistoricoRegistro(models.Model):
    """Uma alteração de valor ou o envio de um registro."""

    registro = models.ForeignKey(
        RegistroIndicador,
        on_delete=models.CASCADE,
        related_name="historico",
    )
    usuario_id = models.PositiveIntegerField(null=True, blank=True)
    usuario_nome = models.CharField(max_length=200, blank=True)
    ocorrido_em = models.DateTimeField(auto_now_add=True)
    valor_anterior = models.TextField(blank=True)
    novo_valor = models.TextField(blank=True)
    motivo = models.TextField(blank=True)

    class Meta:
        verbose_name = "histórico do registro"
        verbose_name_plural = "históricos do registro"
        ordering = ["-ocorrido_em", "-id"]

    def __str__(self):
        return f"{self.registro_id} {self.valor_anterior} → {self.novo_valor}"
