from django.urls import path

from .views import EnviarRegistros, RegistroDetalhe, Registros

urlpatterns = [
    path("registros/", Registros.as_view(), name="coleta-registros"),
    path("registros/enviar/", EnviarRegistros.as_view(), name="coleta-enviar"),
    path("registros/<int:pk>/", RegistroDetalhe.as_view(), name="coleta-registro"),
]
