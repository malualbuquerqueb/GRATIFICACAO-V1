from django.contrib import admin

from .models import Ciclo


@admin.register(Ciclo)
class CicloAdmin(admin.ModelAdmin):
    list_display = ("ano", "mes", "status", "aberto_em", "encerrado_em")
    list_filter = ("status", "ano")
