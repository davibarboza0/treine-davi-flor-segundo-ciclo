from django.contrib.auth import authenticate, get_user_model
from django.core.management.base import BaseCommand, CommandError

User = get_user_model()


class Command(BaseCommand):
    help = "Cria/atualiza conta de lojista ou valida login (--check-only)."

    def add_arguments(self, parser):
        parser.add_argument("--email", required=True)
        parser.add_argument("--password", required=True)
        parser.add_argument("--username", default="")
        parser.add_argument(
            "--check-only",
            action="store_true",
            help="Apenas valida credenciais e papel de lojista sem alterar o banco.",
        )

    def handle(self, *args, **options):
        email = options["email"].strip().lower()
        password = options["password"]
        username = options["username"].strip() or email.split("@")[0]

        if options["check_only"]:
            user = authenticate(username=email, password=password)
            if user is None:
                existing = User.objects.filter(email=email).first()
                if existing:
                    user = authenticate(username=existing.username, password=password)

            if not user or not user.is_active:
                raise CommandError("Credenciais inválidas ou conta inativa.")

            if getattr(user, "role", None) != User.Role.LOJISTA:
                raise CommandError("Esta conta não tem permissão de lojista.")

            self.stdout.write(
                self.style.SUCCESS(f"Login OK (CLI): {user.email} (role={user.role})")
            )
            return

        user, created = User.objects.get_or_create(
            email=email,
            defaults={
                "username": username,
                "role": User.Role.LOJISTA,
                "is_active": True,
            },
        )
        user.role = User.Role.LOJISTA
        user.is_active = True
        user.set_password(password)
        user.save()

        action = "Criado" if created else "Atualizado"
        self.stdout.write(self.style.SUCCESS(f"{action} lojista: {user.email}"))