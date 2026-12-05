from django.urls import path

from .views import JulgarRecurso, Recursos

urlpatterns = [
    path("recursos/", Recursos.as_view(), name="recurso-recursos"),
    path("recursos/<int:pk>/julgar/", JulgarRecurso.as_view(), name="recurso-julgar"),
]
