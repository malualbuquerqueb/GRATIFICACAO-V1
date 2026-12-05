from django.urls import path

from .views import Remessas

urlpatterns = [
    path("remessas/", Remessas.as_view(), name="pagamento-remessas"),
]
