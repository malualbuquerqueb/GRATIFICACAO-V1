from django.urls import path

from .api import Ciclos, EncerrarCiclo

urlpatterns = [
    path("ciclos/", Ciclos.as_view(), name="apuracao-ciclos"),
    path(
        "ciclos/<int:ano>-<int:mes>/encerrar/",
        EncerrarCiclo.as_view(),
        name="apuracao-encerrar-ciclo",
    ),
]
