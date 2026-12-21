from django.contrib import admin
from .models import Categoria, Produto, VariacaoProduto


@admin.register(Categoria)
class CategoriaAdmin(admin.ModelAdmin):
    list_display = ("id", "nome", "slug", "is_active")
    list_filter = ("is_active",)
    search_fields = ("nome", "slug")


@admin.register(Produto)
class ProdutoAdmin(admin.ModelAdmin):
    list_display = ("id", "nome", "preco", "categoria", "is_active")
    list_filter = ("is_active", "categoria")
    search_fields = ("nome",)


@admin.register(VariacaoProduto)
class VariacaoProdutoAdmin(admin.ModelAdmin):
    list_display = ("id", "produto", "tamanho", "cor", "estoque", "updated_at")
    list_filter = ("produto", "tamanho", "cor")
    search_fields = ("produto__nome", "tamanho", "cor")