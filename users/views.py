from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.mail import send_mail
from django.db import transaction
from django.utils import timezone
from rest_framework import status
from rest_framework.generics import CreateAPIView, GenericAPIView, RetrieveAPIView
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework_simplejwt.serializers import TokenRefreshSerializer
from rest_framework_simplejwt.tokens import RefreshToken

from .models import PasswordResetToken
from .serializers import (
    CadastroSerializer,
    ForgotPasswordSerializer,
    LoginSerializer,
    RefreshTokenSerializer,
    ResetPasswordSerializer,
    UsuarioMeSerializer,
)
from .validators import validar_idade_minima

User = get_user_model()
NEUTRAL_MESSAGE = "Se o e-mail estiver cadastrado, enviaremos instruções para redefinir a senha."


class CadastroView(CreateAPIView):
    permission_classes = [AllowAny]
    serializer_class = CadastroSerializer

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        refresh = RefreshToken.for_user(user)
        headers = self.get_success_headers(serializer.data)
        return Response(
            {
                "user": UsuarioMeSerializer(user).data,
                "access": str(refresh.access_token),
                "refresh": str(refresh),
            },
            status=status.HTTP_201_CREATED,
            headers=headers,
        )


class LoginView(GenericAPIView):
    """Login exclusivo de clientes."""

    permission_classes = [AllowAny]
    serializer_class = LoginSerializer

    def post(self, request):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        email = serializer.validated_data["email"].strip().lower()
        password = serializer.validated_data["password"]

        user = User.objects.filter(email__iexact=email, is_active=True).first()
        if not user or not user.check_password(password):
            return Response(
                {"detail": "Credenciais inválidas."},
                status=status.HTTP_401_UNAUTHORIZED,
            )

        if user.role != User.Role.CLIENTE or user.is_staff or user.is_superuser:
            return Response(
                {"detail": "Use o endpoint de login de funcionário."},
                status=status.HTTP_403_FORBIDDEN,
            )

        if user.data_nascimento is None:
            return Response(
                {
                    "detail": (
                        "Data de nascimento não cadastrada. "
                        "É necessário ter pelo menos 18 anos para acessar o site."
                    )
                },
                status=status.HTTP_403_FORBIDDEN,
            )

        try:
            validar_idade_minima(user.data_nascimento)
        except DjangoValidationError as exc:
            return Response(
                {"detail": exc.messages[0]},
                status=status.HTTP_403_FORBIDDEN,
            )

        refresh = RefreshToken.for_user(user)
        return Response(
            {
                "access": str(refresh.access_token),
                "refresh": str(refresh),
                "user": UsuarioMeSerializer(user).data,
            },
            status=status.HTTP_200_OK,
        )


class FuncionarioLoginView(GenericAPIView):
    """Login exclusivo de funcionários/lojistas."""

    permission_classes = [AllowAny]
    serializer_class = LoginSerializer

    def post(self, request):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        email = serializer.validated_data["email"].strip().lower()
        password = serializer.validated_data["password"]

        user = User.objects.filter(email__iexact=email, is_active=True).first()
        if not user or not user.check_password(password):
            return Response(
                {"detail": "Credenciais inválidas."},
                status=status.HTTP_401_UNAUTHORIZED,
            )

        if user.role != User.Role.LOJISTA and not user.is_staff and not user.is_superuser:
            return Response(
                {"detail": "Conta de cliente não pode logar no painel de funcionário."},
                status=status.HTTP_403_FORBIDDEN,
            )

        refresh = RefreshToken.for_user(user)
        return Response(
            {
                "access": str(refresh.access_token),
                "refresh": str(refresh),
                "user": UsuarioMeSerializer(user).data,
            },
            status=status.HTTP_200_OK,
        )


class RefreshView(GenericAPIView):
    permission_classes = [AllowAny]
    serializer_class = RefreshTokenSerializer

    def post(self, request):
        serializer = TokenRefreshSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        return Response(serializer.validated_data, status=status.HTTP_200_OK)


class MeView(RetrieveAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = UsuarioMeSerializer

    def get_object(self):
        return self.request.user


class ForgotPasswordView(GenericAPIView):
    permission_classes = [AllowAny]
    serializer_class = ForgotPasswordSerializer

    def post(self, request):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        email = serializer.validated_data["email"].strip().lower()
        user = User.objects.filter(email__iexact=email, is_active=True).first()

        if user:
            minutes = getattr(settings, "PASSWORD_RESET_TIMEOUT_MINUTES", 30)
            _, raw_token = PasswordResetToken.issue_for_user(user, minutes=minutes)
            reset_url = f"{settings.FRONTEND_RESET_URL}?token={raw_token}"

            send_mail(
                subject="Recuperação de senha - New Style",
                message=(
                    f"Seu token de recuperação (válido por {minutes} minutos):\n"
                    f"{raw_token}\n\n"
                    f"Link: {reset_url}\n\n"
                    "Se não solicitou esta alteração, ignore este e-mail."
                ),
                from_email=settings.DEFAULT_FROM_EMAIL,
                recipient_list=[user.email],
                fail_silently=False,
            )

        return Response({"detail": NEUTRAL_MESSAGE}, status=status.HTTP_200_OK)


class ResetPasswordView(GenericAPIView):
    permission_classes = [AllowAny]
    serializer_class = ResetPasswordSerializer

    def post(self, request):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        raw_token = serializer.validated_data["token"]
        new_password = serializer.validated_data["new_password"]
        token_hash = PasswordResetToken.hash_token(raw_token)

        with transaction.atomic():
            reset_token = (
                PasswordResetToken.objects.select_for_update()
                .select_related("user")
                .filter(token_hash=token_hash)
                .first()
            )

            if not reset_token or reset_token.is_used or reset_token.is_expired:
                return Response(
                    {"detail": "Token inválido, expirado ou já utilizado."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            user = reset_token.user
            if not user.is_active:
                return Response(
                    {"detail": "Conta inativa."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            try:
                validate_password(new_password, user=user)
            except DjangoValidationError as exc:
                return Response(
                    {"new_password": list(exc.messages)},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            if user.check_password(new_password):
                return Response(
                    {"new_password": ["A nova senha não pode ser igual à senha atual."]},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            user.set_password(new_password)
            user.save(update_fields=["password"])

            reset_token.used_at = timezone.now()
            reset_token.save(update_fields=["used_at"])

        return Response({"detail": "Senha redefinida com sucesso."}, status=status.HTTP_200_OK)