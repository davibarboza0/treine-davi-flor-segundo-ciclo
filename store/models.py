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


class MetodoPagamento(models.Model):
    class Tipo(models.TextChoices):
        CREDITO = "CREDITO", "Cartão de crédito"
        DEBITO = "DEBITO", "Cartão de débito"
        PIX = "PIX", "Pix"

    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="metodos_pagamento",
    )
    tipo = models.CharField(max_length=20, choices=Tipo.choices)
    apelido = models.CharField(max_length=60, blank=True, default="")
    ultimos_4_digitos = models.CharField(max_length=4, blank=True, default="")
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        verbose_name = "Método de pagamento"
        verbose_name_plural = "Métodos de pagamento"

    def __str__(self):
        if self.ultimos_4_digitos:
            return f"{self.tipo} ****{self.ultimos_4_digitos} ({self.usuario})"
        return f"{self.tipo} ({self.usuario})"


class Pedido(models.Model):
    class Status(models.TextChoices):
        PENDENTE = "PENDENTE", "Pendente"
        CONFIRMADO = "CONFIRMADO", "Confirmado"
        ENVIADO = "ENVIADO", "Enviado"
        ENTREGUE = "ENTREGUE", "Entregue"
        CANCELADO = "CANCELADO", "Cancelado"

    STATUS_ATIVOS = (
        Status.PENDENTE,
        Status.CONFIRMADO,
        Status.ENVIADO,
    )
    STATUS_FINALIZADOS = (
        Status.ENTREGUE,
        Status.CANCELADO,
    )
    TRANSICOES_VALIDAS = {
        Status.PENDENTE: (Status.CONFIRMADO, Status.CANCELADO),
        Status.CONFIRMADO: (Status.ENVIADO, Status.CANCELADO),
        Status.ENVIADO: (Status.ENTREGUE,),
        Status.ENTREGUE: (),
        Status.CANCELADO: (),
    }

    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="pedidos",
    )
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDENTE,
    )
    total = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
    )

    endereco_cep = models.CharField(max_length=8)
    endereco_rua = models.CharField(max_length=150)
    endereco_numero = models.CharField(max_length=20)
    endereco_bairro = models.CharField(max_length=100)
    endereco_cidade = models.CharField(max_length=100)
    endereco_uf = models.CharField(max_length=2)

    metodo_pagamento = models.ForeignKey(
        MetodoPagamento,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="pedidos",
    )
    pagamento_tipo = models.CharField(
        max_length=20,
        choices=MetodoPagamento.Tipo.choices,
    )
    pagamento_ultimos_4_digitos = models.CharField(
        max_length=4,
        blank=True,
        default="",
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        verbose_name = "Pedido"
        verbose_name_plural = "Pedidos"

    def __str__(self):
        return f"Pedido #{self.pk} - {self.usuario} ({self.status})"


class ItemPedido(models.Model):
    pedido = models.ForeignKey(
        Pedido,
        on_delete=models.CASCADE,
        related_name="itens",
    )
    variacao = models.ForeignKey(
        VariacaoProduto,
        on_delete=models.PROTECT,
        related_name="itens_pedido",
    )
    produto_nome = models.CharField(max_length=150)
    tamanho = models.CharField(max_length=30)
    cor = models.CharField(max_length=50)
    preco_unitario = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
    )
    quantidade = models.PositiveIntegerField(validators=[MinValueValidator(1)])

    class Meta:
        ordering = ["id"]
        verbose_name = "Item do pedido"
        verbose_name_plural = "Itens do pedido"

    @property
    def subtotal(self):
        return (self.preco_unitario * self.quantidade).quantize(Decimal("0.01"))

    def __str__(self):
        return f"{self.quantidade}x {self.produto_nome} ({self.tamanho} / {self.cor})"