import hashlib
import secrets
from datetime import timedelta

from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q
from django.utils import timezone

from .validators import (
    CPF_FORMAT_RE,
    normalizar_cpf,
    validar_cpf,
    validar_idade_minima,
)


class Usuario(AbstractUser):
    class Role(models.TextChoices):
        CLIENTE = "cliente", "Cliente"
        LOJISTA = "lojista", "Lojista"

    email = models.EmailField(unique=True)
    role = models.CharField(
        max_length=20,
        choices=Role.choices,
        default=Role.CLIENTE,
    )

    nome_completo = models.CharField(max_length=150, blank=True, default="")
    data_nascimento = models.DateField(
        null=True,
        blank=True,
        validators=[validar_idade_minima],
    )
    telefone = models.CharField(max_length=20, blank=True, default="")
    cpf = models.CharField(
        max_length=14,
        blank=True,
        default="",
        validators=[validar_cpf],
    )
    cep = models.CharField(max_length=9, blank=True, default="")
    endereco = models.CharField(max_length=255, blank=True, default="")

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["username"]

    class Meta:
        verbose_name = "Usuário"
        verbose_name_plural = "Usuários"
        constraints = [
            models.UniqueConstraint(
                fields=["cpf"],
                condition=~Q(cpf=""),
                name="unique_cpf_nao_vazio",
                violation_error_message="Este CPF já está cadastrado.",
            )
        ]

    def clean(self):
        super().clean()

        if self.cpf:
            raw_cpf = self.cpf.strip()
            if CPF_FORMAT_RE.fullmatch(raw_cpf):
                self.cpf = normalizar_cpf(raw_cpf)

        is_cliente_comum = (
            self.role == self.Role.CLIENTE
            and not self.is_staff
            and not self.is_superuser
        )
        errors = {}
        if is_cliente_comum:
            if not (self.cpf or "").strip():
                errors["cpf"] = "O CPF é obrigatório para clientes."
            if self.data_nascimento is None:
                errors["data_nascimento"] = (
                    "A data de nascimento é obrigatória para clientes."
                )
        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        if self.email:
            self.email = self.email.strip().lower()
        if self.cpf:
            raw_cpf = self.cpf.strip()
            self.cpf = (
                normalizar_cpf(raw_cpf)
                if CPF_FORMAT_RE.fullmatch(raw_cpf)
                else raw_cpf
            )
        else:
            self.cpf = ""
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.email} ({self.role})"


class PasswordResetToken(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="password_reset_tokens",
    )
    token_hash = models.CharField(max_length=64, unique=True, db_index=True)
    expires_at = models.DateTimeField()
    used_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    @staticmethod
    def hash_token(raw_token: str) -> str:
        return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()

    @classmethod
    def issue_for_user(cls, user, minutes: int = 30):
        cls.objects.filter(user=user, used_at__isnull=True).update(used_at=timezone.now())
        raw_token = secrets.token_urlsafe(32)
        expires_at = timezone.now() + timedelta(minutes=minutes)
        record = cls.objects.create(
            user=user,
            token_hash=cls.hash_token(raw_token),
            expires_at=expires_at,
        )
        return record, raw_token

    @property
    def is_expired(self) -> bool:
        return timezone.now() >= self.expires_at

    @property
    def is_used(self) -> bool:
        return self.used_at is not None