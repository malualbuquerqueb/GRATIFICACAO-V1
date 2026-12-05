"""Remessa da competência para a folha de pagamento.

Não há chave estrangeira para apuração, cadastro ou acesso. A competência é
ano e mês. A remessa gerada não é editada e não há confirmação de retorno.
"""

from django.core.exceptions import ValidationError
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


class Remessa(models.Model):
    """Registro de uma remessa já gerada. O arquivo em si não volta a ser editado."""

    ano = models.PositiveSmallIntegerField(validators=_VALIDADOR_ANO)
    mes = models.PositiveSmallIntegerField(validators=_VALIDADOR_MES)
    gerada_em = models.DateTimeField(auto_now_add=True)
    usuario_id = models.PositiveIntegerField()
    usuario_nome = models.CharField(max_length=200, blank=True)
    quantidade_linhas = models.PositiveIntegerField()
    quantidade_fora = models.PositiveIntegerField()
    arquivo = models.CharField(max_length=80)

    class Meta:
        verbose_name = "remessa"
        verbose_name_plural = "remessas"
        ordering = ["-gerada_em", "-id"]
        indexes = [
            models.Index(fields=["ano", "mes"], name="remessa_ano_mes_idx"),
        ]

    def __str__(self):
        return self.arquivo

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValidationError("A remessa gerada não pode ser alterada.")
        return super().save(*args, **kwargs)
