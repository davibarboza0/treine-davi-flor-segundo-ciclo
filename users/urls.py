from django.urls import path
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.reverse import reverse
from .views import (
    CadastroView,
    ForgotPasswordView,
    LoginView,
    MeView,
    RefreshView,
    ResetPasswordView,
)


@api_view(["GET"])
@permission_classes([AllowAny])
def cliente_api_root(request, format=None):
    return Response(
        {
            "cadastro": reverse("auth-cadastro", request=request, format=format),
            "login": reverse("auth-login", request=request, format=format),
            "refresh": reverse("auth-refresh", request=request, format=format),
            "me": reverse("auth-me", request=request, format=format),
            "forgot_password": reverse("forgot-password", request=request, format=format),
            "reset_password": reverse("reset-password", request=request, format=format),
            "carrinho": reverse("carrinho-detail", request=request, format=format),
        }
    )


urlpatterns = [
    path("cliente/", cliente_api_root, name="cliente-api-root"),
    path("auth/cadastro/", CadastroView.as_view(), name="auth-cadastro"),
    path("auth/login/", LoginView.as_view(), name="auth-login"),
    path("auth/refresh/", RefreshView.as_view(), name="auth-refresh"),
    path("auth/me/", MeView.as_view(), name="auth-me"),
    path("auth/forgot-password/", ForgotPasswordView.as_view(), name="forgot-password"),
    path("auth/reset-password/", ResetPasswordView.as_view(), name="reset-password"),
]