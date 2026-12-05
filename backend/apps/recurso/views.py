"""HTTP do recurso. A regra fica em services."""

from django.core.exceptions import PermissionDenied, ValidationError
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.acesso.interface import ExigePermissao

from .serializers import RecursoSerializer
from .services import PERMISSAO_JULGAR, RecursoNaoEncontrado
from . import services


def _erro(exc: ValidationError) -> Response:
    detalhe = exc.message_dict if hasattr(exc, "error_dict") else {"erros": exc.messages}
    return Response(detalhe, status=status.HTTP_400_BAD_REQUEST)


def _proibido() -> Response:
    return Response(
        {"detail": "Você não tem permissão para executar esta operação."},
        status=status.HTTP_403_FORBIDDEN,
    )


class Recursos(APIView):
    """GET e POST /api/recurso/recursos/"""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        try:
            recursos = services.listar(
                request.user,
                request,
                request.query_params.get("ano"),
                request.query_params.get("mes"),
                request.query_params.get("status"),
            )
        except ValidationError as exc:
            return _erro(exc)
        except PermissionDenied:
            return _proibido()
        return Response(RecursoSerializer(recursos, many=True).data)

    def post(self, request):
        try:
            recurso = services.apresentar(
                request.user,
                request,
                request.data.get("ano"),
                request.data.get("mes"),
                request.data.get("motivo"),
                request.data.get("indicador_id"),
                request.data.get("indicador_codigo"),
            )
        except ValidationError as exc:
            return _erro(exc)
        except PermissionDenied:
            return _proibido()
        return Response(RecursoSerializer(recurso).data, status=status.HTTP_201_CREATED)


class JulgarRecurso(APIView):
    """POST /api/recurso/recursos/{id}/julgar/"""

    permission_classes = [ExigePermissao]
    permissoes_exigidas = (PERMISSAO_JULGAR,)

    def post(self, request, pk):
        try:
            recurso = services.julgar(
                request.user,
                pk,
                request.data.get("decisao"),
                request.data.get("justificativa"),
                request.data.get("valor_corrigido"),
            )
        except RecursoNaoEncontrado as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_404_NOT_FOUND)
        except ValidationError as exc:
            return _erro(exc)
        except PermissionDenied:
            return _proibido()
        return Response(RecursoSerializer(recurso).data)
