from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response

from .models import Categoria, Produto, VariacaoProduto
from .permissions import IsLojista
from .serializers import (
    CategoriaSerializer,
    ProdutoSerializer,
    VariacaoProdutoSerializer,
)


def _is_lojista(user):
    return bool(
        user
        and user.is_authenticated
        and (
            getattr(user, "role", None) == "lojista"
            or user.is_staff
            or user.is_superuser
        )
    )


class CategoriaViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Categoria.objects.filter(is_active=True)
    serializer_class = CategoriaSerializer
    permission_classes = [AllowAny]


class ProdutoViewSet(viewsets.ModelViewSet):
    serializer_class = ProdutoSerializer
    http_method_names = ["get", "post", "put", "patch", "head", "options"]

    def get_queryset(self):
        qs = Produto.objects.select_related("categoria")
        if _is_lojista(self.request.user):
            return qs
        return qs.filter(is_active=True)

    def get_permissions(self):
        if self.action in ["list", "retrieve"]:
            return [AllowAny()]
        return [IsAuthenticated(), IsLojista()]

    def destroy(self, request, *args, **kwargs):
        return Response(
            {"detail": "Exclusão física não permitida. Desative o produto."},
            status=status.HTTP_405_METHOD_NOT_ALLOWED,
        )

    @action(detail=True, methods=["post", "patch"], url_path="toggle-active")
    def toggle_active(self, request, pk=None):
        produto = self.get_object()
        if "is_active" in request.data and isinstance(request.data["is_active"], bool):
            produto.is_active = request.data["is_active"]
        else:
            produto.is_active = not produto.is_active
        produto.save(update_fields=["is_active", "updated_at"])
        serializer = self.get_serializer(produto)
        return Response(serializer.data, status=status.HTTP_200_OK)


class VariacaoProdutoViewSet(viewsets.ModelViewSet):
    serializer_class = VariacaoProdutoSerializer
    http_method_names = ["get", "post", "put", "patch", "head", "options"]

    def get_queryset(self):
        qs = VariacaoProduto.objects.select_related("produto")

        produto_id = self.request.query_params.get("produto")
        if produto_id:
            if produto_id.isdigit():
                qs = qs.filter(produto_id=int(produto_id))
            else:
                return qs.none()

        if _is_lojista(self.request.user):
            return qs
        return qs.filter(produto__is_active=True, estoque__gt=0)

    def get_permissions(self):
        if self.action in ["list", "retrieve"]:
            return [AllowAny()]
        return [IsAuthenticated(), IsLojista()]

    def destroy(self, request, *args, **kwargs):
        return Response(
            {
                "detail": "Exclusão física não permitida. Para tirar a variação de venda, zere o estoque."
            },
            status=status.HTTP_405_METHOD_NOT_ALLOWED,
        )