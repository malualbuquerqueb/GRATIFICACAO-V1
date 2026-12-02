from django.urls import path

from .api import Calcular, Ciclos, EncerrarCiclo, Homologar, Resultados, Resumo

urlpatterns = [
    path("ciclos/", Ciclos.as_view(), name="apuracao-ciclos"),
    path(
        "ciclos/<int:ano>-<int:mes>/encerrar/",
        EncerrarCiclo.as_view(),
        name="apuracao-encerrar-ciclo",
    ),
    path(
        "ciclos/<int:ano>-<int:mes>/calcular/",
        Calcular.as_view(),
        name="apuracao-calcular",
    ),
    path(
        "ciclos/<int:ano>-<int:mes>/homologar/",
        Homologar.as_view(),
        name="apuracao-homologar",
    ),
    path("resultados/", Resultados.as_view(), name="apuracao-resultados"),
    path("resumo/", Resumo.as_view(), name="apuracao-resumo"),
]
