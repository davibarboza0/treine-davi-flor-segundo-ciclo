from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from .models import PasswordResetToken, Usuario


@admin.register(Usuario)
class UsuarioAdmin(UserAdmin):
    list_display = ("email", "username", "nome_completo", "role", "is_staff", "is_superuser", "is_active")
    list_filter = ("role", "is_active", "is_staff", "is_superuser")
    search_fields = ("email", "username", "nome_completo", "cpf")
    ordering = ("email",)

    fieldsets = UserAdmin.fieldsets + (
        (
            "Dados New Style",
            {
                "fields": (
                    "role",
                    "nome_completo",
                    "data_nascimento",
                    "telefone",
                    "cpf",
                    "cep",
                    "endereco",
                )
            },
        ),
    )

    add_fieldsets = UserAdmin.add_fieldsets + (
        (
            "Dados New Style",
            {
                "fields": (
                    "email",
                    "role",
                    "nome_completo",
                    "data_nascimento",
                    "telefone",
                    "cpf",
                    "cep",
                    "endereco",
                )
            },
        ),
    )


@admin.register(PasswordResetToken)
class PasswordResetTokenAdmin(admin.ModelAdmin):
    list_display = ("user", "expires_at", "used_at", "created_at")
    readonly_fields = ("token_hash", "created_at")