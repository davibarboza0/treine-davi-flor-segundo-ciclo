from django.urls import include, path
from rest_framework.routers import DefaultRouter
from .views import CategoriaViewSet, ProdutoViewSet, VariacaoProdutoViewSet

router = DefaultRouter()
router.register("categorias", CategoriaViewSet, basename="categoria")
router.register("produtos", ProdutoViewSet, basename="produto")
router.register("variacoes", VariacaoProdutoViewSet, basename="variacao")

urlpatterns = [
    path("", include(router.urls)),
]