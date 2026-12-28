from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.reverse import reverse


@api_view(["GET"])
@permission_classes([AllowAny])
def api_root(request, format=None):
    return Response(
        {
            "categorias": reverse("categoria-list", request=request, format=format),
            "produtos": reverse("produto-list", request=request, format=format),
            "variacoes": reverse("variacao-list", request=request, format=format),
            "carrinho": reverse("carrinho-detail", request=request, format=format),
            "carrinho_itens": reverse("carrinho-item-list", request=request, format=format),
            "payment_methods": reverse("payment-method-list", request=request, format=format),
            "orders": reverse("order-list", request=request, format=format),
            "cliente": reverse("cliente-api-root", request=request, format=format),
        }
    )


urlpatterns = [
    path("admin/", admin.site.urls),
    path("api-auth/", include("rest_framework.urls")),
    path("api/", api_root, name="api-root"),
    path("api/", include("users.urls")),
    path("api/", include("store.urls")),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)