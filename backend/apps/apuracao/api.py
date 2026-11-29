"""HTTP do ciclo de avaliação. A regra fica em services."""

from django.core.exceptions import PermissionDenied, ValidationError
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.acesso.interface import ExigePermissao

from .models import Ciclo
from .serializers import CicloSerializer
from .services import PERMISSAO_ENCERRAR_CICLO, CicloNaoEncontrado
from . import services


def _erro(exc: ValidationError) -> Response:
    detalhe = exc.message_dict if hasattr(exc, "error_dict") else {"erros": exc.messages}
    return Response(detalhe, status=status.HTTP_400_BAD_REQUEST)


class Ciclos(APIView):
    """GET lista os ciclos. POST abre o ciclo de uma competência (ano e mês)."""

    permissoes_exigidas = (PERMISSAO_ENCERRAR_CICLO,)

    def get_permissions(self):
        if self.request.method == "POST":
            return [ExigePermissao()]
        return [IsAuthenticated()]

    def get(self, request):
        ciclos = Ciclo.objects.all()
        return Response(
            {
                "progresso": services.progresso_por_status(),
                "ciclos": CicloSerializer(ciclos, many=True).data,
            }
        )

    def post(self, request):
        try:
            ciclo = services.abrir_ciclo(
                request.user,
                request.data.get("ano"),
                request.data.get("mes"),
            )
        except ValidationError as exc:
            return _erro(exc)
        except PermissionDenied:
            return Response(status=status.HTTP_403_FORBIDDEN)
        return Response(CicloSerializer(ciclo).data, status=status.HTTP_201_CREATED)


class EncerrarCiclo(APIView):
    """POST /api/apuracao/ciclos/{ano}-{mes}/encerrar/"""

    permission_classes = [ExigePermissao]
    permissoes_exigidas = (PERMISSAO_ENCERRAR_CICLO,)

    def post(self, request, ano, mes):
        try:
            ciclo = services.encerrar_ciclo(request.user, ano, mes)
        except CicloNaoEncontrado as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_404_NOT_FOUND)
        except ValidationError as exc:
            return _erro(exc)
        except PermissionDenied:
            return Response(status=status.HTTP_403_FORBIDDEN)
        return Response(CicloSerializer(ciclo).data)
