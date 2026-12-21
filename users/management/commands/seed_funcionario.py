from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand

User = get_user_model()


class Command(BaseCommand):
    help = "Cria ou atualiza um funcionário/lojista exclusivamente pelo terminal."

    def add_arguments(self, parser):
        parser.add_argument("--email", required=True)
        parser.add_argument("--password", required=True)
        parser.add_argument("--username", default="")
        parser.add_argument("--nome-completo", default="")
        parser.add_argument(
            "--superuser",
            action="store_true",
            help="Marca também is_superuser=True para acesso ao /admin/.",
        )

    def handle(self, *args, **options):
        email = options["email"].strip().lower()
        password = options["password"]
        username = (options["username"] or "").strip() or email.split("@")[0]
        nome_completo = (options["nome_completo"] or "").strip()
        is_superuser = bool(options["superuser"])

        user, created = User.objects.get_or_create(
            email=email,
            defaults={
                "username": username,
                "nome_completo": nome_completo,
                "role": User.Role.LOJISTA,
                "is_staff": True,
                "is_superuser": is_superuser,
                "is_active": True,
            },
        )

        user.username = username
        if nome_completo:
            user.nome_completo = nome_completo
        user.role = User.Role.LOJISTA
        user.is_staff = True
        user.is_active = True
        if is_superuser:
            user.is_superuser = True
        user.set_password(password)
        user.save()

        tipo = "admin/superuser" if user.is_superuser else "funcionário"
        acao = "Criado" if created else "Atualizado"
        self.stdout.write(self.style.SUCCESS(f"{acao} {tipo}: {user.email}"))