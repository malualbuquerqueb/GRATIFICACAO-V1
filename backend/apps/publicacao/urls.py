from django.urls import path

from .api import CompetenciasPublicadas, Exportar, MinhaPontuacao

urlpatterns = [
    path("competencias/", CompetenciasPublicadas.as_view(), name="publicacao-competencias"),
    path("minha-pontuacao/", MinhaPontuacao.as_view(), name="publicacao-minha-pontuacao"),
    path("exportar/", Exportar.as_view(), name="publicacao-exportar"),
]
