from django.contrib import admin

from .models import Remessa


@admin.register(Remessa)
class RemessaAdmin(admin.ModelAdmin):
    list_display = (
        "arquivo",
        "ano",
        "mes",
        "gerada_em",
        "usuario_nome",
        "quantidade_linhas",
        "quantidade_fora",
    )
    list_filter = ("ano", "mes")

    def has_change_permission(self, request, obj=None):
        return False
