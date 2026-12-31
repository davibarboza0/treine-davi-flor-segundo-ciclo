import re
from collections.abc import Mapping
from decimal import Decimal

from rest_framework import serializers

from .models import (
    Carrinho,
    Categoria,
    ItemCarrinho,
    ItemPedido,
    MetodoPagamento,
    Pedido,
    Produto,
    VariacaoProduto,
)

CEP_FORMAT_RE = re.compile(r"^(?:\d{8}|\d{5}-\d{3})$")
ULTIMOS_4_RE = re.compile(r"^\d{4}$")
CARTAO_COMPLETO_RE = re.compile(r"(?<!\d)(?:\d[ -]?){12,}\d(?!\d)")
UFS_BRASIL = {
    "AC", "AL", "AP", "AM", "BA", "CE", "DF", "ES", "GO",
    "MA", "MT", "MS", "MG", "PA", "PB", "PR", "PE", "PI",
    "RJ", "RN", "RS", "RO", "RR", "SC", "SP", "SE", "TO",
}

CAMPOS_PAGAMENTO_PERMITIDOS = {"tipo", "apelido", "ultimos_4_digitos"}
CAMPOS_FORM_IGNORADOS = {"csrfmiddlewaretoken"}
CAMPOS_NUMERO_CARTAO = {
    "numero_cartao",
    "numero_do_cartao",
    "numero_completo",
    "numero_completo_cartao",
    "num_cartao",
    "n_cartao",
    "cartao_numero",
    "numero",
    "card_number",
    "cardnumber",
    "full_card_number",
    "full_number",
    "card_num",
    "card_no",
    "cc_number",
    "cc_num",
    "pan",
    "card_pan",
    "primary_account_number",
    "cartao",
    "card",
}
CAMPOS_CVV = {
    "cvv",
    "cvc",
    "cvv2",
    "cvc2",
    "ccv",
    "cid",
    "csc",
    "security_code",
    "card_security_code",
    "verification_code",
    "card_verification_code",
    "cvv_code",
    "cvc_code",
    "codigo_seguranca",
    "codigo_de_seguranca",
    "cod_seguranca",
    "codigo_verificacao",
    "codigo_cvv",
    "cod_cvv",
}


def _normalizar_chave(chave):
    if not isinstance(chave, str):
        return ""
    return re.sub(r"[\s\-]+", "_", chave.strip().lower())


def _valor_parece_cartao(valor):
    if isinstance(valor, bool) or valor is None:
        return False
    if isinstance(valor, (str, int)):
        return bool(CARTAO_COMPLETO_RE.search(str(valor)))
    return False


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


class _TipoPagamentoChoiceField(serializers.ChoiceField):
    def to_internal_value(self, data):
        if isinstance(data, str):
            data = data.strip().upper()
        return super().to_internal_value(data)


class MetodoPagamentoCreateSerializer(serializers.Serializer):
    tipo = _TipoPagamentoChoiceField(
        choices=MetodoPagamento.Tipo.choices,
        error_messages={
            "invalid_choice": "Tipo inválido. Use CREDITO, DEBITO ou PIX.",
            "required": "O tipo de pagamento é obrigatório.",
        },
    )
    apelido = serializers.CharField(
        max_length=60,
        required=False,
        allow_blank=True,
        default="",
        trim_whitespace=True,
    )
    ultimos_4_digitos = serializers.CharField(
        max_length=4,
        required=False,
        allow_blank=True,
        default="",
        trim_whitespace=True,
        error_messages={
            "max_length": "Informe exatamente os 4 últimos dígitos do cartão.",
        },
    )

    def to_internal_value(self, data):
        if not isinstance(data, Mapping):
            return super().to_internal_value(data)

        erros_proibidos = {}
        for chave in data.keys():
            chave_norm = _normalizar_chave(chave)
            if (
                chave_norm in CAMPOS_PAGAMENTO_PERMITIDOS
                or chave_norm in CAMPOS_FORM_IGNORADOS
            ):
                continue

            if chave_norm in CAMPOS_NUMERO_CARTAO or any(
                termo in chave_norm
                for termo in (
                    "card_number",
                    "cardnumber",
                    "numero_cartao",
                    "numero_completo",
                )
            ):
                erros_proibidos[str(chave)] = [
                    "Número completo do cartão não é aceito nem armazenado. "
                    "Informe apenas os 4 últimos dígitos em 'ultimos_4_digitos'."
                ]
            elif chave_norm in CAMPOS_CVV or any(
                termo in chave_norm
                for termo in ("cvv", "cvc", "ccv", "seguranca", "security_code")
            ):
                erros_proibidos[str(chave)] = [
                    "CVV/código de segurança não é aceito nem armazenado."
                ]
            elif _valor_parece_cartao(data.get(chave)):
                erros_proibidos[str(chave)] = [
                    "Número completo do cartão não é aceito nem armazenado. "
                    "Informe apenas os 4 últimos dígitos em 'ultimos_4_digitos'."
                ]
            else:
                erros_proibidos[str(chave)] = [
                    "Campo não permitido. Envie apenas 'tipo', 'apelido' e 'ultimos_4_digitos'."
                ]

        if "ultimos_4_digitos" in data:
            raw_last4 = data.get("ultimos_4_digitos")
            if isinstance(raw_last4, (bool, float, Decimal)):
                erros_proibidos["ultimos_4_digitos"] = [
                    "Informe exatamente 4 dígitos numéricos (ex.: 4242)."
                ]
            elif _valor_parece_cartao(raw_last4):
                erros_proibidos["ultimos_4_digitos"] = [
                    "Número completo do cartão não é aceito nem armazenado. "
                    "Informe apenas os 4 últimos dígitos."
                ]

        try:
            attrs = super().to_internal_value(data)
        except serializers.ValidationError as exc:
            if isinstance(exc.detail, dict):
                raise serializers.ValidationError({**exc.detail, **erros_proibidos})
            raise

        if erros_proibidos:
            raise serializers.ValidationError(erros_proibidos)
        return attrs

    def validate_apelido(self, value):
        value = (value or "").strip()
        if CARTAO_COMPLETO_RE.search(value):
            raise serializers.ValidationError(
                "Não informe o número completo do cartão no apelido."
            )
        return value

    def validate_ultimos_4_digitos(self, value):
        value = (value or "").strip()
        if value and not ULTIMOS_4_RE.fullmatch(value):
            raise serializers.ValidationError(
                "Informe exatamente 4 dígitos numéricos (ex.: 4242)."
            )
        return value

    def validate(self, attrs):
        tipo = attrs["tipo"]
        ultimos_4 = attrs.get("ultimos_4_digitos", "")

        if tipo in (MetodoPagamento.Tipo.CREDITO, MetodoPagamento.Tipo.DEBITO):
            if not ultimos_4:
                raise serializers.ValidationError(
                    {
                        "ultimos_4_digitos": (
                            "Informe os 4 últimos dígitos para cartão de crédito ou débito."
                        )
                    }
                )
        elif tipo == MetodoPagamento.Tipo.PIX and ultimos_4:
            raise serializers.ValidationError(
                {
                    "ultimos_4_digitos": (
                        "Método PIX não deve informar últimos 4 dígitos do cartão."
                    )
                }
            )
        return attrs

    def create(self, validated_data):
        return MetodoPagamento.objects.create(**validated_data)


class MetodoPagamentoSerializer(serializers.ModelSerializer):
    url = serializers.HyperlinkedIdentityField(view_name="payment-method-detail")

    class Meta:
        model = MetodoPagamento
        fields = (
            "id",
            "url",
            "tipo",
            "apelido",
            "ultimos_4_digitos",
            "is_active",
            "created_at",
        )
        read_only_fields = fields


class OwnedMetodoPagamentoChoiceField(serializers.PrimaryKeyRelatedField):
    def to_internal_value(self, data):
        if isinstance(data, bool):
            self.fail("incorrect_type", data_type=type(data).__name__)
        return super().to_internal_value(data)


class EnderecoPedidoSerializer(serializers.Serializer):
    cep = serializers.CharField(
        max_length=9,
        required=True,
        allow_blank=False,
        trim_whitespace=True,
        error_messages={
            "required": "O CEP é obrigatório.",
            "blank": "O CEP não pode ficar em branco.",
        },
    )
    rua = serializers.CharField(
        max_length=150,
        required=True,
        allow_blank=False,
        trim_whitespace=True,
        error_messages={
            "required": "A rua é obrigatória.",
            "blank": "A rua não pode ficar em branco.",
        },
    )
    numero = serializers.CharField(
        max_length=20,
        required=True,
        allow_blank=False,
        trim_whitespace=True,
        error_messages={
            "required": "O número é obrigatório.",
            "blank": "O número não pode ficar em branco.",
        },
    )
    bairro = serializers.CharField(
        max_length=100,
        required=True,
        allow_blank=False,
        trim_whitespace=True,
        error_messages={
            "required": "O bairro é obrigatório.",
            "blank": "O bairro não pode ficar em branco.",
        },
    )
    cidade = serializers.CharField(
        max_length=100,
        required=True,
        allow_blank=False,
        trim_whitespace=True,
        error_messages={
            "required": "A cidade é obrigatória.",
            "blank": "A cidade não pode ficar em branco.",
        },
    )
    uf = serializers.CharField(
        max_length=2,
        required=True,
        allow_blank=False,
        trim_whitespace=True,
        error_messages={
            "required": "A UF é obrigatória.",
            "blank": "A UF não pode ficar em branco.",
            "max_length": "Informe uma UF válida com 2 letras.",
        },
    )

    def validate_cep(self, value):
        raw = value.strip()
        if not CEP_FORMAT_RE.fullmatch(raw):
            raise serializers.ValidationError(
                "CEP inválido. Informe 8 dígitos (ex.: 59000000 ou 59000-000)."
            )
        return re.sub(r"\D", "", raw)

    def validate_uf(self, value):
        uf = value.strip().upper()
        if uf not in UFS_BRASIL:
            raise serializers.ValidationError("UF inválida. Use a sigla do estado (ex.: RN).")
        return uf


class PedidoCreateSerializer(serializers.Serializer):
    endereco = EnderecoPedidoSerializer(required=True)
    payment_method_id = OwnedMetodoPagamentoChoiceField(
        source="metodo_pagamento",
        queryset=MetodoPagamento.objects.none(),
        error_messages={
            "does_not_exist": "Método de pagamento inválido ou não pertence ao usuário.",
            "incorrect_type": "Informe um ID de método de pagamento válido.",
            "null": "O método de pagamento é obrigatório.",
            "required": "O método de pagamento é obrigatório.",
        },
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        request = self.context.get("request")
        user = getattr(request, "user", None)
        if user and user.is_authenticated:
            self.fields["payment_method_id"].queryset = MetodoPagamento.objects.filter(
                usuario=user,
                is_active=True,
            ).order_by("-created_at", "-id")


class _StatusChoiceField(serializers.ChoiceField):
    def to_internal_value(self, data):
        if isinstance(data, str):
            data = data.strip().upper()
        return super().to_internal_value(data)


class PedidoStatusUpdateSerializer(serializers.Serializer):
    status = _StatusChoiceField(
        choices=Pedido.Status.choices,
        required=True,
        allow_null=False,
        error_messages={
            "invalid_choice": (
                "Status inválido. Use PENDENTE, CONFIRMADO, ENVIADO, "
                "ENTREGUE ou CANCELADO."
            ),
            "null": "O status é obrigatório.",
            "required": "O status é obrigatório.",
        },
    )


class ItemPedidoSerializer(serializers.ModelSerializer):
    variacao_id = serializers.IntegerField(source="variacao.id", read_only=True)
    produto_id = serializers.IntegerField(source="variacao.produto_id", read_only=True)
    subtotal = serializers.DecimalField(
        max_digits=12,
        decimal_places=2,
        read_only=True,
    )

    class Meta:
        model = ItemPedido
        fields = (
            "id",
            "variacao_id",
            "produto_id",
            "produto_nome",
            "tamanho",
            "cor",
            "preco_unitario",
            "quantidade",
            "subtotal",
        )
        read_only_fields = fields


class PedidoSerializer(serializers.ModelSerializer):
    url = serializers.HyperlinkedIdentityField(view_name="order-detail")
    itens = ItemPedidoSerializer(many=True, read_only=True)
    total_itens = serializers.SerializerMethodField()
    endereco = serializers.SerializerMethodField()
    pagamento = serializers.SerializerMethodField()
    cliente = serializers.SerializerMethodField()
    transicoes_permitidas = serializers.SerializerMethodField()

    class Meta:
        model = Pedido
        fields = (
            "id",
            "url",
            "status",
            "transicoes_permitidas",
            "cliente",
            "total",
            "total_itens",
            "endereco",
            "pagamento",
            "itens",
            "created_at",
            "updated_at",
        )
        read_only_fields = fields

    def get_total_itens(self, obj):
        return sum(item.quantidade for item in obj.itens.all())

    def get_endereco(self, obj):
        return {
            "cep": obj.endereco_cep,
            "rua": obj.endereco_rua,
            "numero": obj.endereco_numero,
            "bairro": obj.endereco_bairro,
            "cidade": obj.endereco_cidade,
            "uf": obj.endereco_uf,
        }

    def get_pagamento(self, obj):
        return {
            "metodo_pagamento_id": obj.metodo_pagamento_id,
            "tipo": obj.pagamento_tipo,
            "ultimos_4_digitos": obj.pagamento_ultimos_4_digitos,
        }

    def get_cliente(self, obj):
        usuario = obj.usuario
        return {
            "id": usuario.pk,
            "nome_completo": getattr(usuario, "nome_completo", ""),
            "email": getattr(usuario, "email", ""),
            "telefone": getattr(usuario, "telefone", ""),
        }

    def get_transicoes_permitidas(self, obj):
        return list(Pedido.TRANSICOES_VALIDAS.get(obj.status, ()))