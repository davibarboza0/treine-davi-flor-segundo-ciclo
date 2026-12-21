from django.core.management.base import BaseCommand
from django.utils.text import slugify
from store.models import Categoria

CATEGORIAS_FIXAS = [
    "Calças",
    "Bermudas",
    "Blusas",
    "Regatas",
    "Vestidos",
    "Shorts",
    "Saias",
]


class Command(BaseCommand):
    help = "Cria as categorias fixas do catálogo (idempotente)."

    def handle(self, *args, **options):
        for nome in CATEGORIAS_FIXAS:
            slug = slugify(nome)
            obj, created = Categoria.objects.get_or_create(
                slug=slug,
                defaults={"nome": nome, "is_active": True},
            )
            if not created and (obj.nome != nome or not obj.is_active):
                obj.nome = nome
                obj.is_active = True
                obj.save(update_fields=["nome", "is_active"])
                status_txt = "atualizada"
            else:
                status_txt = "criada" if created else "já existia"
            self.stdout.write(f"{obj.nome} ({obj.slug}): {status_txt}")