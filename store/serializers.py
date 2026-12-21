from decimal import Decimal
from rest_framework import serializers
from .models import Categoria, Produto, VariacaoProduto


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