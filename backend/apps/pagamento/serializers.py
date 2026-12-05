from rest_framework import serializers

from .models import Remessa


class RemessaSerializer(serializers.ModelSerializer):
    class Meta:
        model = Remessa
        fields = [
            "id",
            "ano",
            "mes",
            "gerada_em",
            "usuario_id",
            "usuario_nome",
            "quantidade_linhas",
            "quantidade_fora",
            "arquivo",
        ]
        read_only_fields = fields
