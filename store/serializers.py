from decimal import Decimal

from rest_framework import serializers

from .models import (
    Carrinho,
    Categoria,
    ItemCarrinho,
    Produto,
    VariacaoProduto,
)


class CategoriaSerializer(serializers.ModelSerializer):
    class Meta:
        model = Categoria
        fields = ("id", "nome", "slug", "is_active")


class ProdutoSerializer(serializers.ModelSerializer):
    url = serializers.HyperlinkedIdentityField(view_name="produto-detail")
    categoria = CategoriaSerializer(read_only=True)
    categoria_id = serializers.PrimaryKeyRelatedField(
        source="categoria",
        queryset=Categoria.objects.filter(is_active=True),
        write_only=True,
    )

    class Meta:
        model = Produto
        fields = (
            "id",
            "url",
            "nome",
            "descricao",
            "preco",
            "imagem",
            "imagem_url",
            "categoria",
            "categoria_id",
            "is_active",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "created_at", "updated_at")

    def validate_preco(self, value):
        if value is None or value <= Decimal("0"):
            raise serializers.ValidationError("O preço deve ser maior que zero.")
        return value


class VariacaoProdutoSerializer(serializers.ModelSerializer):
    url = serializers.HyperlinkedIdentityField(view_name="variacao-detail")
    produto_url = serializers.HyperlinkedRelatedField(
        source="produto",
        view_name="produto-detail",
        read_only=True,
    )
    produto_nome = serializers.CharField(source="produto.nome", read_only=True)
    estoque = serializers.IntegerField(
        min_value=0,
        error_messages={
            "invalid": "O estoque deve ser um número inteiro válido.",
            "min_value": "O estoque não pode ser negativo.",
            "null": "O estoque é obrigatório.",
            "required": "O estoque é obrigatório.",
        },
    )

    class Meta:
        model = VariacaoProduto
        fields = (
            "id",
            "url",
            "produto",
            "produto_url",
            "produto_nome",
            "tamanho",
            "cor",
            "estoque",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "created_at", "updated_at")

    def validate_tamanho(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("O tamanho não pode ficar em branco.")
        return value

    def validate_cor(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("A cor não pode ficar em branco.")
        return value

    def validate_estoque(self, value):
        initial_data = getattr(self, "initial_data", None)
        raw = initial_data.get("estoque") if hasattr(initial_data, "get") else None
        if (
            isinstance(raw, (bool, float, Decimal))
            or (isinstance(raw, str) and ("." in raw or "," in raw))
        ):
            raise serializers.ValidationError(
                "O estoque deve ser um número inteiro (sem casas decimais)."
            )
        if value < 0:
            raise serializers.ValidationError("O estoque não pode ser negativo.")
        return value

    def validate(self, attrs):
        produto = attrs.get("produto", getattr(self.instance, "produto", None))
        tamanho = attrs.get("tamanho", getattr(self.instance, "tamanho", ""))
        cor = attrs.get("cor", getattr(self.instance, "cor", ""))

        if produto and tamanho and cor:
            qs = VariacaoProduto.objects.filter(
                produto=produto,
                tamanho__iexact=tamanho.strip(),
                cor__iexact=cor.strip(),
            )
            if self.instance is not None:
                qs = qs.exclude(pk=self.instance.pk)
            if qs.exists():
                raise serializers.ValidationError(
                    "Já existe uma variação com este tamanho e cor para este produto."
                )

        return attrs


class ActiveVariacaoChoiceField(serializers.PrimaryKeyRelatedField):
    def get_choices(self, cutoff=None):
        queryset = self.get_queryset()
        if queryset is None:
            return {}
        queryset = queryset.filter(produto__is_active=True, estoque__gt=0)
        if cutoff is not None:
            queryset = queryset[:cutoff]
        return {
            self.to_representation(item): self.display_value(item)
            for item in queryset
        }

    def to_internal_value(self, data):
        if isinstance(data, bool):
            self.fail("incorrect_type", data_type=type(data).__name__)
        return super().to_internal_value(data)


class _QuantidadeField(serializers.IntegerField):
    def __init__(self, **kwargs):
        kwargs.setdefault("min_value", 1)
        kwargs.setdefault(
            "error_messages",
            {
                "invalid": "A quantidade deve ser um número inteiro válido.",
                "min_value": "A quantidade mínima é 1.",
                "null": "A quantidade é obrigatória.",
                "required": "A quantidade é obrigatória.",
            },
        )
        super().__init__(**kwargs)

    def to_internal_value(self, data):
        if (
            isinstance(data, (bool, float, Decimal))
            or (isinstance(data, str) and ("." in data or "," in data))
        ):
            raise serializers.ValidationError(
                "A quantidade deve ser um número inteiro (sem casas decimais)."
            )
        return super().to_internal_value(data)


class ItemCarrinhoCreateSerializer(serializers.Serializer):
    variacao_id = ActiveVariacaoChoiceField(
        source="variacao",
        queryset=VariacaoProduto.objects.select_related("produto"),
        error_messages={
            "does_not_exist": "Variação não encontrada.",
            "incorrect_type": "Informe um ID de variação válido.",
            "null": "A variação é obrigatória.",
            "required": "A variação é obrigatória.",
        },
    )
    quantidade = _QuantidadeField(default=1, initial=1)


class ItemCarrinhoUpdateSerializer(serializers.Serializer):
    quantidade = _QuantidadeField(required=True)


class ItemCarrinhoSerializer(serializers.ModelSerializer):
    url = serializers.HyperlinkedIdentityField(view_name="carrinho-item-detail")
    variacao_id = serializers.IntegerField(source="variacao.id", read_only=True)
    produto_id = serializers.IntegerField(source="variacao.produto.id", read_only=True)
    produto_url = serializers.HyperlinkedRelatedField(
        source="variacao.produto",
        view_name="produto-detail",
        read_only=True,
    )
    produto_nome = serializers.CharField(source="variacao.produto.nome", read_only=True)
    produto_is_active = serializers.BooleanField(
        source="variacao.produto.is_active", read_only=True
    )
    tamanho = serializers.CharField(source="variacao.tamanho", read_only=True)
    cor = serializers.CharField(source="variacao.cor", read_only=True)
    preco_unitario = serializers.DecimalField(
        source="variacao.produto.preco",
        max_digits=10,
        decimal_places=2,
        read_only=True,
    )
    imagem = serializers.ImageField(source="variacao.produto.imagem", read_only=True)
    imagem_url = serializers.URLField(
        source="variacao.produto.imagem_url", read_only=True
    )
    estoque_disponivel = serializers.IntegerField(
        source="variacao.estoque", read_only=True
    )
    subtotal = serializers.DecimalField(
        max_digits=12,
        decimal_places=2,
        read_only=True,
    )
    disponivel = serializers.SerializerMethodField()
    aviso = serializers.SerializerMethodField()

    class Meta:
        model = ItemCarrinho
        fields = (
            "id",
            "url",
            "variacao_id",
            "produto_id",
            "produto_url",
            "produto_nome",
            "produto_is_active",
            "tamanho",
            "cor",
            "preco_unitario",
            "imagem",
            "imagem_url",
            "quantidade",
            "estoque_disponivel",
            "subtotal",
            "disponivel",
            "aviso",
            "created_at",
            "updated_at",
        )
        read_only_fields = fields

    def get_disponivel(self, obj):
        return bool(
            obj.variacao.produto.is_active and obj.quantidade <= obj.variacao.estoque
        )

    def get_aviso(self, obj):
        if not obj.variacao.produto.is_active:
            return "Produto inativo no momento."
        if obj.variacao.estoque <= 0:
            return "Variação sem estoque no momento."
        if obj.quantidade > obj.variacao.estoque:
            return (
                f"Quantidade no carrinho ({obj.quantidade}) excede o estoque "
                f"atual ({obj.variacao.estoque})."
            )
        return None


class CarrinhoSerializer(serializers.ModelSerializer):
    itens = ItemCarrinhoSerializer(many=True, read_only=True)
    total_itens = serializers.SerializerMethodField()
    total = serializers.SerializerMethodField()
    possui_indisponiveis = serializers.SerializerMethodField()

    class Meta:
        model = Carrinho
        fields = (
            "id",
            "itens",
            "total_itens",
            "total",
            "possui_indisponiveis",
            "created_at",
            "updated_at",
        )
        read_only_fields = fields

    def get_total_itens(self, obj):
        return sum(item.quantidade for item in obj.itens.all())

    def get_total(self, obj):
        valor = sum(
            (item.subtotal for item in obj.itens.all()),
            Decimal("0.00"),
        ).quantize(Decimal("0.01"))
        return str(valor)

    def get_possui_indisponiveis(self, obj):
        return any(
            not item.variacao.produto.is_active
            or item.quantidade > item.variacao.estoque
            for item in obj.itens.all()
        )