from django.contrib import admin

from .models import HistoricoRegistro, RegistroIndicador


class HistoricoInline(admin.TabularInline):
    model = HistoricoRegistro
    extra = 0
    can_delete = False


@admin.register(RegistroIndicador)
class RegistroIndicadorAdmin(admin.ModelAdmin):
    list_display = ("indicador_codigo", "avaliado_id", "ano", "mes", "status", "valor")
    list_filter = ("status", "ano", "mes")
    inlines = [HistoricoInline]
