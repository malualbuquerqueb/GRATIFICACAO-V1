from django.contrib import admin

from .models import Recurso


@admin.register(Recurso)
class RecursoAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "ano",
        "mes",
        "avaliado_nome",
        "indicador_codigo",
        "status",
        "apresentado_em",
        "julgado_em",
    )
    list_filter = ("status", "ano", "mes")
    search_fields = ("avaliado_id", "avaliado_nome", "indicador_codigo", "indicador_nome")
