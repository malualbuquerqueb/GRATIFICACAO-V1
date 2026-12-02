"""HTTP da coleta. A regra fica em services."""

from django.core.exceptions import PermissionDenied, ValidationError
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.acesso.interface import ExigePermissao

from .serializers import RegistroSerializer
from .services import PERMISSAO_REGISTRAR, RegistroNaoEncontrado
from . import services


def _erro(exc: ValidationError) -> Response:
    detalhe = exc.message_dict if hasattr(exc, "error_dict") else {"erros": exc.messages}
    return Response(detalhe, status=status.HTTP_400_BAD_REQUEST)


class Registros(APIView):
    """GET /api/coleta/registros/?ano&mes&status&avaliado"""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        try:
            registros = services.listar(
                request,
                request.query_params.get("ano"),
                request.query_params.get("mes"),
                request.query_params.get("status"),
                request.query_params.get("avaliado"),
            )
        except ValidationError as exc:
            return _erro(exc)
        return Response(RegistroSerializer(registros, many=True).data)


class RegistroDetalhe(APIView):
    """PATCH /api/coleta/registros/{id}/ grava o rascunho."""

    permission_classes = [ExigePermissao]
    permissoes_exigidas = (PERMISSAO_REGISTRAR,)

    def patch(self, request, pk):
        valor = request.data.get("valor", request.data.get("valorInformado"))
        try:
            registro = services.salvar_rascunho(
                request.user,
                request,
                pk,
                valor,
                request.data.get("observacoes"),
            )
        except RegistroNaoEncontrado as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_404_NOT_FOUND)
        except ValidationError as exc:
            return _erro(exc)
        except PermissionDenied:
            return Response(status=status.HTTP_403_FORBIDDEN)
        return Response(RegistroSerializer(registro).data)


class EnviarRegistros(APIView):
    """POST /api/coleta/registros/enviar/ envia a competência ou uma seleção."""

    permission_classes = [ExigePermissao]
    permissoes_exigidas = (PERMISSAO_REGISTRAR,)

    def post(self, request):
        try:
            registros = services.enviar(
                request.user,
                request,
                request.data.get("ano"),
                request.data.get("mes"),
                request.data.get("ids"),
                request.data.get("avaliado"),
            )
        except RegistroNaoEncontrado as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_404_NOT_FOUND)
        except ValidationError as exc:
            return _erro(exc)
        except PermissionDenied:
            return Response(status=status.HTTP_403_FORBIDDEN)
        return Response(RegistroSerializer(registros, many=True).data)
