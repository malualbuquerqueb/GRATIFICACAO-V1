"""Saída da coleta no formato de RegistroIndicador do front."""

from django.utils import timezone
from rest_framework import serializers

from .models import HistoricoRegistro
from .services import ROTULOS


def _numero(valor):
    if valor is None:
        return None
    return float(valor)


class HistoricoSerializer(serializers.ModelSerializer):
    id = serializers.SerializerMethodField()
    usuario = serializers.CharField(source="usuario_nome")
    dataHora = serializers.SerializerMethodField()
    valorAnterior = serializers.CharField(source="valor_anterior")
    novoValor = serializers.CharField(source="novo_valor")

    class Meta:
        model = HistoricoRegistro
        fields = ("id", "usuario", "dataHora", "valorAnterior", "novoValor", "motivo")

    def get_id(self, item):
        return str(item.id)

    def get_dataHora(self, item):
        return timezone.localtime(item.ocorrido_em).strftime("%d/%m/%Y %H:%M")


class RegistroSerializer(serializers.Serializer):
    def to_representation(self, registro):
        return {
            "id": str(registro.id),
            "indicadorCodigo": registro.indicador_codigo,
            "indicadorNome": registro.indicador_nome,
            "avaliadoId": registro.avaliado_id,
            "avaliadoNome": registro.avaliado_nome,
            "unidadeId": registro.unidade_id,
            "distritoId": registro.distrito_id,
            "competenciaId": f"{registro.ano}-{registro.mes:02d}",
            "meta": _numero(registro.meta),
            "valorInformado": _numero(registro.valor),
            "valorValidado": None,
            "peso": None,
            "pontos": None,
            "pontuacaoFinal": None,
            "status": ROTULOS[registro.status],
            "responsavel": registro.responsavel_nome,
            "dataAlteracao": timezone.localtime(registro.atualizado_em).strftime("%d/%m/%Y"),
            "observacoes": registro.observacoes,
            "historico": HistoricoSerializer(registro.historico.all(), many=True).data,
        }
