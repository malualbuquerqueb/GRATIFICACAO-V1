"""Rotas do SGGD. Cada componente (apps/<componente>) publica as suas rotas em /api/."""

from django.contrib import admin
from django.urls import include, path
from sggd.health import health
from sggd.observability import observability_check

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/auth/", include("apps.acesso.urls")),
    path("api/", include("apps.cadastro.urls")),
    path("api/", include("apps.auditoria.urls")),
    path("api/normativa/", include("apps.normativa.urls")),
    path("api/apuracao/", include("apps.apuracao.urls")),
    path("api/publicacao/", include("apps.publicacao.urls")),
    path("api/coleta/", include("apps.coleta.urls")),
    path("api/recurso/", include("apps.recurso.urls")),
    path("api/pagamento/", include("apps.pagamento.urls")),
    path("health/", health, name="health"),
    path("observability-check/", observability_check,name="observability-check",),
]
