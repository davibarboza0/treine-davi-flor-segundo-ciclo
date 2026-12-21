import re
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

User = get_user_model()


class CadastroSerializer(serializers.ModelSerializer):
    password = serializers.CharField(
        write_only=True,
        style={"input_type": "password"},
    )
    data_nascimento = serializers.DateField(
        input_formats=["%d/%m/%Y", "%Y-%m-%d"],
        required=False,
        allow_null=True,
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
        digits = re.sub(r"\D", "", value or "")
        if digits and len(digits) != 11:
            raise serializers.ValidationError("CPF deve ter 11 dígitos.")
        return digits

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
            data_nascimento=validated_data.get("data_nascimento"),
            telefone=(validated_data.get("telefone") or "").strip(),
            cpf=validated_data.get("cpf") or "",
            cep=validated_data.get("cep") or "",
            endereco=(validated_data.get("endereco") or "").strip(),
        )
        user.set_password(validated_data["password"])
        user.save()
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