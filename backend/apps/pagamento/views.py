"""HTTP da remessa. A regra fica em services."""

from django.core.exceptions import PermissionDenied, ValidationError
from django.http import HttpResponse
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.acesso.interface import ExigePermissao

from .serializers import RemessaSerializer
from .services import PERMISSAO_ENVIAR
from . import services


def _erro(exc: ValidationError) -> Response:
    detalhe = exc.message_dict if hasattr(exc, "error_dict") else {"erros": exc.messages}
    return Response(detalhe, status=status.HTTP_400_BAD_REQUEST)


class Remessas(APIView):
    """POST gera o CSV. GET lista o histórico da competência."""

    permission_classes = [ExigePermissao]
    permissoes_exigidas = (PERMISSAO_ENVIAR,)

    def get(self, request):
        try:
            remessas = services.listar(
                request.user,
                request.query_params.get("ano"),
                request.query_params.get("mes"),
            )
        except ValidationError as exc:
            return _erro(exc)
        except PermissionDenied:
            return Response(status=status.HTTP_403_FORBIDDEN)
        return Response(RemessaSerializer(remessas, many=True).data)

    def post(self, request):
        try:
            texto, nome = services.gerar(
                request.user,
                request.data.get("ano"),
                request.data.get("mes"),
            )
        except ValidationError as exc:
            return _erro(exc)
        except PermissionDenied:
            return Response(status=status.HTTP_403_FORBIDDEN)
        resposta = HttpResponse(texto, content_type="text/csv; charset=utf-8")
        resposta["Content-Disposition"] = f'attachment; filename="{nome}"'
        return resposta
