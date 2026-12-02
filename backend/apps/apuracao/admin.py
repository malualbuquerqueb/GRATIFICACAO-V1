from django.contrib import admin

from .models import Ciclo, Homologacao, ResultadoAvaliado, ResultadoIndicador


@admin.register(Ciclo)
class CicloAdmin(admin.ModelAdmin):
    list_display = ("ano", "mes", "status", "aberto_em", "encerrado_em")
    list_filter = ("status", "ano")


@admin.register(Homologacao)
class HomologacaoAdmin(admin.ModelAdmin):
    list_display = ("ano", "mes", "situacao", "confirmou_zerados", "calculada_em", "publicada_em")
    list_filter = ("situacao", "ano")


class ResultadoIndicadorInline(admin.TabularInline):
    model = ResultadoIndicador
    extra = 0


@admin.register(ResultadoAvaliado)
class ResultadoAvaliadoAdmin(admin.ModelAdmin):
    list_display = ("ano", "mes", "avaliado_nome", "unidade_id", "distrito_id", "nota")
    list_filter = ("ano", "mes")
    inlines = [ResultadoIndicadorInline]
