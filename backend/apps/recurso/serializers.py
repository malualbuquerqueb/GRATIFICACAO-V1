from rest_framework import serializers

from .models import Recurso


class RecursoSerializer(serializers.ModelSerializer):
    class Meta:
        model = Recurso
        fields = [
            "id",
            "ano",
            "mes",
            "avaliado_id",
            "avaliado_nome",
            "indicador_id",
            "indicador_codigo",
            "indicador_nome",
            "motivo",
            "status",
            "valor_original",
            "valor_corrigido",
            "justificativa",
            "apresentado_em",
            "julgado_em",
        ]
        read_only_fields = fields
