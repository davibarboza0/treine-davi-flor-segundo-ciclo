from decimal import Decimal

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models.functions import Lower


class Categoria(models.Model):
    nome = models.CharField(max_length=80, unique=True)
    slug = models.SlugField(max_length=90, unique=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["nome"]

    def __str__(self):
        return self.nome


class Produto(models.Model):
    categoria = models.ForeignKey(
        Categoria,
        on_delete=models.PROTECT,
        related_name="produtos",
    )
    nome = models.CharField(max_length=150)
    descricao = models.TextField(blank=True, default="")
    preco = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(0.01)],
    )
    imagem = models.ImageField(upload_to="produtos/", blank=True, null=True)
    imagem_url = models.URLField(blank=True, default="")
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.nome


class VariacaoProduto(models.Model):
    produto = models.ForeignKey(
        Produto,
        on_delete=models.PROTECT,
        related_name="variacoes",
    )
    tamanho = models.CharField(max_length=30)
    cor = models.CharField(max_length=50)
    estoque = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["produto", "tamanho", "cor"]
        verbose_name = "Variação de produto"
        verbose_name_plural = "Variações de produto"
        constraints = [
            models.UniqueConstraint(
                Lower("tamanho"),
                Lower("cor"),
                "produto",
                name="unique_variacao_por_produto_ci",
            )
        ]

    def save(self, *args, **kwargs):
        if isinstance(self.tamanho, str):
            self.tamanho = self.tamanho.strip()
        if isinstance(self.cor, str):
            self.cor = self.cor.strip()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.produto.nome} - {self.tamanho} / {self.cor} (estoque: {self.estoque})"


class Carrinho(models.Model):
    usuario = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="carrinho",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Carrinho"
        verbose_name_plural = "Carrinhos"

    def __str__(self):
        return f"Carrinho de {self.usuario}"


class ItemCarrinho(models.Model):
    carrinho = models.ForeignKey(
        Carrinho,
        on_delete=models.CASCADE,
        related_name="itens",
    )
    variacao = models.ForeignKey(
        VariacaoProduto,
        on_delete=models.PROTECT,
        related_name="itens_carrinho",
    )
    quantidade = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["created_at", "id"]
        verbose_name = "Item do carrinho"
        verbose_name_plural = "Itens do carrinho"
        constraints = [
            models.UniqueConstraint(
                fields=["carrinho", "variacao"],
                name="unique_variacao_por_carrinho",
            )
        ]

    @property
    def subtotal(self):
        return (self.variacao.produto.preco * self.quantidade).quantize(
            Decimal("0.01")
        )

    def __str__(self):
        return f"{self.quantidade}x {self.variacao}"