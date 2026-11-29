from rest_framework import serializers

from .models import Ciclo

_MESES = (
    "",
    "Janeiro",
    "Fevereiro",
    "Março",
    "Abril",
    "Maio",
    "Junho",
    "Julho",
    "Agosto",
    "Setembro",
    "Outubro",
    "Novembro",
    "Dezembro",
)


class CicloSerializer(serializers.ModelSerializer):
    identificador = serializers.SerializerMethodField()
    label = serializers.SerializerMethodField()

    class Meta:
        model = Ciclo
        fields = (
            "identificador",
            "ano",
            "mes",
            "label",
            "status",
            "aberto_em",
            "encerrado_em",
        )

    def get_identificador(self, ciclo):
        return f"{ciclo.ano}-{ciclo.mes:02d}"

    def get_label(self, ciclo):
        return f"{_MESES[ciclo.mes]}/{ciclo.ano}"
