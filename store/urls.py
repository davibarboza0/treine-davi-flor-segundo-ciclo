from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    CarrinhoView,
    CategoriaViewSet,
    ItemCarrinhoViewSet,
    MetodoPagamentoViewSet,
    PedidoViewSet,
    ProdutoViewSet,
    VariacaoProdutoViewSet,
)

router = DefaultRouter()
router.register("categorias", CategoriaViewSet, basename="categoria")
router.register("produtos", ProdutoViewSet, basename="produto")
router.register("variacoes", VariacaoProdutoViewSet, basename="variacao")
router.register("carrinho/itens", ItemCarrinhoViewSet, basename="carrinho-item")
router.register("payment-methods", MetodoPagamentoViewSet, basename="payment-method")
router.register("orders", PedidoViewSet, basename="order")

urlpatterns = [
    path("carrinho/", CarrinhoView.as_view(), name="carrinho-detail"),
    path("", include(router.urls)),
]