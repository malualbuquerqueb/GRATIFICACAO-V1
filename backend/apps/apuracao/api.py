"""HTTP do ciclo de avaliação e da apuração. A regra fica em services e calculo."""

from django.core.exceptions import PermissionDenied, ValidationError
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.acesso.interface import ExigePermissao, usuario_tem_permissao
from apps.cadastro.interface import escopo_do_request

from . import calculo, services
from .calculo import PERMISSAO_HOMOLOGAR
from .models import Ciclo
from .serializers import CicloSerializer
from .services import PERMISSAO_ENCERRAR_CICLO, CicloNaoEncontrado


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


class Calcular(APIView):
    """POST /api/apuracao/ciclos/{ano}-{mes}/calcular/"""

    permission_classes = [ExigePermissao]
    permissoes_exigidas = (PERMISSAO_HOMOLOGAR,)

    def post(self, request, ano, mes):
        try:
            payload = calculo.calcular(request.user, ano, mes)
        except CicloNaoEncontrado as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_404_NOT_FOUND)
        except ValidationError as exc:
            return _erro(exc)
        except PermissionDenied:
            return Response(status=status.HTTP_403_FORBIDDEN)
        return Response(payload)


class Homologar(APIView):
    """POST /api/apuracao/ciclos/{ano}-{mes}/homologar/

    O corpo traz a confirmação dos indicadores que ficarão zerados
    (``confirmar_zerados`` ou a lista ``zerados``). Ao homologar, a
    competência é publicada.
    """

    permission_classes = [ExigePermissao]
    permissoes_exigidas = (PERMISSAO_HOMOLOGAR,)

    def post(self, request, ano, mes):
        dados = request.data if isinstance(request.data, dict) else {}
        try:
            payload = calculo.homologar(
                request.user,
                ano,
                mes,
                confirmar_zerados=dados.get("confirmar_zerados", False),
                zerados=dados.get("zerados"),
            )
        except CicloNaoEncontrado as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_404_NOT_FOUND)
        except ValidationError as exc:
            return _erro(exc)
        except PermissionDenied:
            return Response(status=status.HTTP_403_FORBIDDEN)
        return Response(payload)


class Resultados(APIView):
    """GET /api/apuracao/resultados/?ano&mes"""

    permission_classes = [ExigePermissao]
    permissoes_exigidas = (PERMISSAO_HOMOLOGAR,)

    def get(self, request):
        try:
            payload = calculo.consultar_resultados(
                request.query_params.get("ano"),
                request.query_params.get("mes"),
            )
        except ValidationError as exc:
            return _erro(exc)
        return Response(payload)


class Resumo(APIView):
    """GET /api/apuracao/resumo/?ano&mes — notas de unidade e de distrito.

    Quem homologa vê o município. Os demais ficam no próprio escopo: a média
    do distrito continua sendo a de todos os avaliados do distrito.
    """

    permission_classes = [IsAuthenticated]

    def get(self, request):
        try:
            payload = calculo.consultar_resumo(
                request.query_params.get("ano"),
                request.query_params.get("mes"),
            )
        except ValidationError as exc:
            return _erro(exc)
        return Response(_recortar(request, payload))


def _recortar(request, resumo):
    if usuario_tem_permissao(request.user, PERMISSAO_HOMOLOGAR):
        return resumo
    escopo = escopo_do_request(request)
    if escopo.municipal:
        return resumo
    unidades = resumo["unidades"]
    distritos = resumo["distritos"]
    if escopo.vazio:
        unidades, distritos = [], []
    elif escopo.unidade_id:
        unidades = [item for item in unidades if item["unidade_id"] == escopo.unidade_id]
        distrito_id = escopo.distrito_id
        distritos = [item for item in distritos if distrito_id and item["distrito_id"] == distrito_id]
    elif escopo.distrito_id:
        unidades = [item for item in unidades if item["distrito_id"] == escopo.distrito_id]
        distritos = [item for item in distritos if item["distrito_id"] == escopo.distrito_id]
    return {**resumo, "unidades": unidades, "distritos": distritos}
