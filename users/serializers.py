import re

from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, transaction
from rest_framework import serializers

from .validators import validar_cpf, validar_idade_minima

User = get_user_model()


class CadastroSerializer(serializers.ModelSerializer):
    password = serializers.CharField(
        write_only=True,
        style={"input_type": "password"},
    )
    data_nascimento = serializers.DateField(
        input_formats=["%d/%m/%Y", "%Y-%m-%d"],
        required=True,
        allow_null=False,
        error_messages={
            "required": "A data de nascimento é obrigatória.",
            "null": "A data de nascimento é obrigatória.",
            "invalid": "Data de nascimento inválida. Use DD/MM/AAAA ou AAAA-MM-DD.",
        },
    )
    cpf = serializers.CharField(
        max_length=14,
        required=True,
        allow_blank=False,
        error_messages={
            "required": "O CPF é obrigatório.",
            "blank": "O CPF não pode ficar em branco.",
            "null": "O CPF é obrigatório.",
            "max_length": "Formato de CPF inválido. Use 000.000.000-00 ou 00000000000.",
        },
    )

    class Meta:
        model = User
        fields = (
            "id",
            "nome_completo",
            "data_nascimento",
            "telefone",
            "cpf",
            "cep",
            "endereco",
            "email",
            "username",
            "password",
            "role",
        )
        read_only_fields = ("id", "role")
        extra_kwargs = {
            "username": {"required": False, "allow_blank": True},
        }

    def validate_email(self, value):
        normalized = value.strip().lower()
        if User.objects.filter(email__iexact=normalized).exists():
            raise serializers.ValidationError("Este e-mail já está em uso.")
        return normalized

    def validate_cpf(self, value):
        try:
            cpf = validar_cpf(value)
        except DjangoValidationError as exc:
            raise serializers.ValidationError(exc.messages[0])

        if User.objects.filter(cpf=cpf).exists():
            raise serializers.ValidationError("Este CPF já está em uso.")
        return cpf

    def validate_data_nascimento(self, value):
        try:
            return validar_idade_minima(value)
        except DjangoValidationError as exc:
            raise serializers.ValidationError(exc.messages[0])

    def validate_cep(self, value):
        digits = re.sub(r"\D", "", value or "")
        if digits and len(digits) != 8:
            raise serializers.ValidationError("CEP deve ter 8 dígitos.")
        return digits

    def validate_password(self, value):
        try:
            validate_password(value)
        except DjangoValidationError as exc:
            raise serializers.ValidationError(list(exc.messages))
        return value

    def create(self, validated_data):
        validated_data.pop("role", None)
        email = validated_data["email"]
        username = (validated_data.get("username") or "").strip() or email.split("@")[0]

        user = User(
            email=email,
            username=username,
            role=User.Role.CLIENTE,
            nome_completo=(validated_data.get("nome_completo") or "").strip(),
            data_nascimento=validated_data["data_nascimento"],
            telefone=(validated_data.get("telefone") or "").strip(),
            cpf=validated_data["cpf"],
            cep=validated_data.get("cep") or "",
            endereco=(validated_data.get("endereco") or "").strip(),
        )
        user.set_password(validated_data["password"])

        try:
            with transaction.atomic():
                user.save()
        except IntegrityError:
            if User.objects.filter(cpf=user.cpf).exists():
                raise serializers.ValidationError({"cpf": "Este CPF já está em uso."})
            if User.objects.filter(email__iexact=user.email).exists():
                raise serializers.ValidationError(
                    {"email": "Este e-mail já está em uso."}
                )
            raise

        return user


class LoginSerializer(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(
        write_only=True,
        style={"input_type": "password"},
    )


class RefreshTokenSerializer(serializers.Serializer):
    refresh = serializers.CharField()


class UsuarioMeSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = (
            "id",
            "email",
            "username",
            "role",
            "is_active",
            "nome_completo",
            "data_nascimento",
            "telefone",
            "cpf",
            "cep",
            "endereco",
        )


class ForgotPasswordSerializer(serializers.Serializer):
    email = serializers.EmailField()


class ResetPasswordSerializer(serializers.Serializer):
    token = serializers.CharField(write_only=True)
    new_password = serializers.CharField(
        write_only=True,
        style={"input_type": "password"},
    )

    def validate_new_password(self, value):
        user = self.context.get("user")
        try:
            validate_password(value, user=user)
        except DjangoValidationError as exc:
            raise serializers.ValidationError(list(exc.messages))

        if user and user.check_password(value):
            raise serializers.ValidationError(
                "A nova senha não pode ser igual à senha atual."
            )
        return value