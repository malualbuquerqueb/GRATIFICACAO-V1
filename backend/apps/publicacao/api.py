"""HTTP da consulta e da exportação. A regra fica em services."""

from django.core.exceptions import PermissionDenied, ValidationError
from django.http import HttpResponse
from rest_framework import status
from rest_framework.permissions import BasePermission, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.acesso.interface import ExigePermissao

from . import services
from .services import (
    PERMISSAO_CONSULTAR,
    AvaliadoNaoVinculado,
    CompetenciaNaoPublicada,
    ResultadoIndisponivel,
)


def _erro(exc: ValidationError) -> Response:
    detalhe = exc.message_dict if hasattr(exc, "error_dict") else {"erros": exc.messages}
    return Response(detalhe, status=status.HTTP_400_BAD_REQUEST)


def _nao_encontrado(exc: Exception) -> Response:
    return Response({"detail": str(exc)}, status=status.HTTP_404_NOT_FOUND)


class PodeExportar(BasePermission):
    """CAM/SECOGE e Técnico. O avaliado não exporta o resultado dos outros."""

    message = "Você não tem permissão para exportar os resultados."

    def has_permission(self, request, view):
        return services.pode_exportar(request.user)


class CompetenciasPublicadas(APIView):
    """GET /api/publicacao/competencias/"""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(services.listar_competencias())


class MinhaPontuacao(APIView):
    """GET /api/publicacao/minha-pontuacao/?ano&mes

    Só a nota de quem está logado, com o detalhe dos indicadores e as médias
    da unidade e do distrito. Competência não publicada responde 404.
    """

    permission_classes = [ExigePermissao]
    permissoes_exigidas = (PERMISSAO_CONSULTAR,)

    def get(self, request):
        try:
            payload = services.minha_pontuacao(
                request,
                request.query_params.get("ano"),
                request.query_params.get("mes"),
            )
        except ValidationError as exc:
            return _erro(exc)
        except (CompetenciaNaoPublicada, AvaliadoNaoVinculado, ResultadoIndisponivel) as exc:
            return _nao_encontrado(exc)
        return Response(payload)


class Exportar(APIView):
    """GET /api/publicacao/exportar/?ano&mes — CSV no escopo de quem pediu."""

    permission_classes = [PodeExportar]

    def get(self, request):
        try:
            texto, nome = services.exportar_csv(
                request.user,
                request,
                request.query_params.get("ano"),
                request.query_params.get("mes"),
            )
        except ValidationError as exc:
            return _erro(exc)
        except CompetenciaNaoPublicada as exc:
            return _nao_encontrado(exc)
        except PermissionDenied:
            return Response(status=status.HTTP_403_FORBIDDEN)
        resposta = HttpResponse(texto, content_type="text/csv; charset=utf-8")
        resposta["Content-Disposition"] = f'attachment; filename="{nome}"'
        return resposta
