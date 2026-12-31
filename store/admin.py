from decimal import Decimal

from django import forms
from django.contrib import admin, messages
from django.db import transaction
from django.db.models import F
from django.utils import timezone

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
from .serializers import CARTAO_COMPLETO_RE, ULTIMOS_4_RE


def _limpar_carrinhos():
    from .views import _limpar_itens_indisponiveis

    return _limpar_itens_indisponiveis()


def _restaurar_estoque_pedido(pedido_pk):
    itens = list(
        ItemPedido.objects.filter(pedido_id=pedido_pk).values(
            "variacao_id", "quantidade"
        )
    )
    qtd_por_variacao = {}
    for item in itens:
        vid = item["variacao_id"]
        qtd_por_variacao[vid] = qtd_por_variacao.get(vid, 0) + item["quantidade"]

    variacao_ids = sorted(qtd_por_variacao.keys())
    if not variacao_ids:
        return

    list(
        VariacaoProduto.objects.select_for_update()
        .filter(pk__in=variacao_ids)
        .order_by("pk")
        .values_list("pk", flat=True)
    )
    agora = timezone.now()
    for vid in variacao_ids:
        VariacaoProduto.objects.filter(pk=vid).update(
            estoque=F("estoque") + qtd_por_variacao[vid],
            updated_at=agora,
        )


def _aplicar_transicao_pedido(pedido_pk, novo_status):
    """Aplica transição atômica; retorna (ok, status_anterior, motivo_erro)."""
    with transaction.atomic():
        pedido = Pedido.objects.select_for_update().get(pk=pedido_pk)
        status_atual = pedido.status
        permitidos = Pedido.TRANSICOES_VALIDAS.get(status_atual, ())

        if novo_status not in permitidos:
            permitidos_texto = (
                ", ".join(permitidos) if permitidos else "nenhuma (status final)"
            )
            return (
                False,
                status_atual,
                f"transição inválida de '{status_atual}' para '{novo_status}' "
                f"(permitidas: {permitidos_texto})",
            )

        updated = Pedido.objects.filter(
            pk=pedido.pk,
            status=status_atual,
        ).update(
            status=novo_status,
            updated_at=timezone.now(),
        )
        if updated == 0:
            return (
                False,
                status_atual,
                "status alterado simultaneamente por outra requisição",
            )

        if novo_status == Pedido.Status.CANCELADO:
            _restaurar_estoque_pedido(pedido.pk)

        return True, status_atual, None


class VariacaoProdutoInline(admin.TabularInline):
    model = VariacaoProduto
    extra = 0
    fields = ("tamanho", "cor", "estoque")
    show_change_link = True


class ItemCarrinhoInline(admin.TabularInline):
    model = ItemCarrinho
    extra = 0
    fields = ("variacao", "quantidade", "subtotal_display", "updated_at")
    readonly_fields = ("subtotal_display", "updated_at")

    @admin.display(description="Subtotal")
    def subtotal_display(self, obj):
        if not obj.pk:
            return "-"
        return f"R$ {obj.subtotal:.2f}"


class ItemPedidoInline(admin.TabularInline):
    model = ItemPedido
    extra = 0
    can_delete = False
    fields = (
        "variacao",
        "produto_nome",
        "tamanho",
        "cor",
        "preco_unitario",
        "quantidade",
        "subtotal_display",
    )
    readonly_fields = fields

    def has_add_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    @admin.display(description="Subtotal")
    def subtotal_display(self, obj):
        if not obj.pk:
            return "-"
        return f"R$ {obj.subtotal:.2f}"


class MetodoPagamentoAdminForm(forms.ModelForm):
    class Meta:
        model = MetodoPagamento
        fields = "__all__"

    def clean_apelido(self):
        value = (self.cleaned_data.get("apelido") or "").strip()
        if CARTAO_COMPLETO_RE.search(value):
            raise forms.ValidationError(
                "Não informe o número completo do cartão no apelido."
            )
        return value

    def clean_ultimos_4_digitos(self):
        value = (self.cleaned_data.get("ultimos_4_digitos") or "").strip()
        if value and not ULTIMOS_4_RE.fullmatch(value):
            raise forms.ValidationError(
                "Informe exatamente 4 dígitos numéricos (ex.: 4242)."
            )
        return value

    def clean(self):
        cleaned = super().clean()
        tipo = cleaned.get("tipo")
        ultimos_4 = (cleaned.get("ultimos_4_digitos") or "").strip()

        if tipo in (MetodoPagamento.Tipo.CREDITO, MetodoPagamento.Tipo.DEBITO):
            if not ultimos_4:
                self.add_error(
                    "ultimos_4_digitos",
                    "Informe os 4 últimos dígitos para cartão de crédito ou débito.",
                )
        elif tipo == MetodoPagamento.Tipo.PIX and ultimos_4:
            self.add_error(
                "ultimos_4_digitos",
                "Método PIX não deve informar últimos 4 dígitos do cartão.",
            )
        return cleaned


class PedidoAdminForm(forms.ModelForm):
    class Meta:
        model = Pedido
        fields = "__all__"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance and self.instance.pk and "status" in self.fields:
            status_atual = self.instance.status
            permitidos = Pedido.TRANSICOES_VALIDAS.get(status_atual, ())
            opcoes_permitidas = {status_atual, *permitidos}
            self.fields["status"].choices = [
                (valor, label)
                for valor, label in Pedido.Status.choices
                if valor in opcoes_permitidas
            ]

    def clean_status(self):
        novo_status = self.cleaned_data["status"]
        if not (self.instance and self.instance.pk):
            return novo_status

        status_atual = (
            Pedido.objects.filter(pk=self.instance.pk)
            .values_list("status", flat=True)
            .first()
        )
        if status_atual is None or novo_status == status_atual:
            return novo_status

        permitidos = Pedido.TRANSICOES_VALIDAS.get(status_atual, ())
        if novo_status not in permitidos:
            permitidos_texto = (
                ", ".join(permitidos) if permitidos else "nenhuma (status final)"
            )
            raise forms.ValidationError(
                f"Transição inválida: não é possível alterar de '{status_atual}' "
                f"para '{novo_status}'. Permitidas: {permitidos_texto}."
            )
        return novo_status


@admin.register(Categoria)
class CategoriaAdmin(admin.ModelAdmin):
    list_display = ("id", "nome", "slug", "is_active")
    list_filter = ("is_active",)
    search_fields = ("nome", "slug")
    prepopulated_fields = {"slug": ("nome",)}


@admin.register(Produto)
class ProdutoAdmin(admin.ModelAdmin):
    list_display = ("id", "nome", "preco", "categoria", "is_active")
    list_filter = ("is_active", "categoria")
    search_fields = ("nome",)
    readonly_fields = ("created_at", "updated_at")
    inlines = [VariacaoProdutoInline]

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        if not obj.is_active:
            _limpar_carrinhos()

    def save_related(self, request, form, formsets, change):
        super().save_related(request, form, formsets, change)
        _limpar_carrinhos()


@admin.register(VariacaoProduto)
class VariacaoProdutoAdmin(admin.ModelAdmin):
    list_display = ("id", "produto", "tamanho", "cor", "estoque", "updated_at")
    list_filter = ("produto", "tamanho", "cor")
    search_fields = ("produto__nome", "tamanho", "cor")
    readonly_fields = ("created_at", "updated_at")

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        _limpar_carrinhos()


@admin.register(Carrinho)
class CarrinhoAdmin(admin.ModelAdmin):
    list_display = ("id", "usuario", "total_itens", "total_display", "updated_at")
    search_fields = ("usuario__email",)
    readonly_fields = ("created_at", "updated_at")
    inlines = [ItemCarrinhoInline]

    def get_queryset(self, request):
        return (
            super()
            .get_queryset(request)
            .select_related("usuario")
            .prefetch_related("itens__variacao__produto")
        )

    @admin.display(description="Itens")
    def total_itens(self, obj):
        return sum(item.quantidade for item in obj.itens.all())

    @admin.display(description="Total")
    def total_display(self, obj):
        total = sum(
            (item.subtotal for item in obj.itens.all()),
            Decimal("0.00"),
        ).quantize(Decimal("0.01"))
        return f"R$ {total:.2f}"


@admin.register(MetodoPagamento)
class MetodoPagamentoAdmin(admin.ModelAdmin):
    form = MetodoPagamentoAdminForm
    list_display = (
        "id",
        "usuario",
        "tipo",
        "apelido",
        "ultimos_4_digitos",
        "is_active",
        "created_at",
    )
    list_filter = ("tipo", "is_active")
    search_fields = ("usuario__email", "apelido", "ultimos_4_digitos")
    readonly_fields = ("created_at", "updated_at")
    actions = ["desativar_metodos"]

    @admin.action(description="Desativar métodos de pagamento selecionados")
    def desativar_metodos(self, request, queryset):
        qtd = queryset.filter(is_active=True).update(
            is_active=False,
            updated_at=timezone.now(),
        )
        self.message_user(
            request,
            f"{qtd} método(s) de pagamento desativado(s).",
            level=messages.SUCCESS,
        )


@admin.register(Pedido)
class PedidoAdmin(admin.ModelAdmin):
    form = PedidoAdminForm
    list_display = (
        "id",
        "usuario",
        "status",
        "total",
        "total_itens_display",
        "pagamento_tipo",
        "endereco_cidade",
        "endereco_uf",
        "created_at",
        "updated_at",
    )
    list_filter = ("status", "pagamento_tipo", "endereco_uf", "created_at")
    search_fields = ("=id", "usuario__email", "endereco_cep", "endereco_cidade")
    ordering = ("created_at", "id")
    readonly_fields = (
        "usuario",
        "total",
        "total_itens_display",
        "transicoes_permitidas_display",
        "endereco_cep",
        "endereco_rua",
        "endereco_numero",
        "endereco_bairro",
        "endereco_cidade",
        "endereco_uf",
        "metodo_pagamento",
        "pagamento_tipo",
        "pagamento_ultimos_4_digitos",
        "created_at",
        "updated_at",
    )
    fieldsets = (
        (
            "Pedido",
            {
                "fields": (
                    "usuario",
                    "status",
                    "transicoes_permitidas_display",
                    "total",
                    "total_itens_display",
                    "created_at",
                    "updated_at",
                )
            },
        ),
        (
            "Endereço de entrega (snapshot)",
            {
                "fields": (
                    "endereco_cep",
                    "endereco_rua",
                    "endereco_numero",
                    "endereco_bairro",
                    "endereco_cidade",
                    "endereco_uf",
                )
            },
        ),
        (
            "Pagamento (snapshot)",
            {
                "fields": (
                    "metodo_pagamento",
                    "pagamento_tipo",
                    "pagamento_ultimos_4_digitos",
                )
            },
        ),
    )
    inlines = [ItemPedidoInline]
    actions = [
        "confirmar_pedidos",
        "enviar_pedidos",
        "entregar_pedidos",
        "cancelar_pedidos",
    ]

    def get_queryset(self, request):
        return (
            super()
            .get_queryset(request)
            .select_related("usuario", "metodo_pagamento")
            .prefetch_related("itens")
        )

    def get_readonly_fields(self, request, obj=None):
        readonly = list(super().get_readonly_fields(request, obj))
        if obj is not None and obj.status in Pedido.STATUS_FINALIZADOS:
            if "status" not in readonly:
                readonly.append("status")
        return tuple(readonly)

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def save_model(self, request, obj, form, change):
        if not change:
            super().save_model(request, obj, form, change)
            return

        novo_status = form.cleaned_data.get("status", obj.status)
        with transaction.atomic():
            pedido_db = Pedido.objects.select_for_update().get(pk=obj.pk)
            if novo_status == pedido_db.status:
                return

        ok, _, motivo = _aplicar_transicao_pedido(obj.pk, novo_status)
        if not ok:
            self.message_user(
                request,
                f"Pedido #{obj.pk} não foi atualizado: {motivo}.",
                level=messages.ERROR,
            )
            return

        obj.status = novo_status
        if novo_status == Pedido.Status.CANCELADO:
            self.message_user(
                request,
                f"Pedido #{obj.pk} cancelado e estoque das variações devolvido.",
                level=messages.INFO,
            )

    @admin.display(description="Itens")
    def total_itens_display(self, obj):
        return sum(item.quantidade for item in obj.itens.all())

    @admin.display(description="Transições permitidas")
    def transicoes_permitidas_display(self, obj):
        permitidas = Pedido.TRANSICOES_VALIDAS.get(obj.status, ())
        return ", ".join(permitidas) if permitidas else "Nenhuma (status final)"

    def _executar_transicao_em_lote(self, request, queryset, novo_status):
        atualizados = 0
        ignorados = []

        for pedido in queryset.order_by("pk"):
            ok, _, motivo = _aplicar_transicao_pedido(pedido.pk, novo_status)
            if ok:
                atualizados += 1
            else:
                ignorados.append(f"#{pedido.pk} ({motivo})")

        if atualizados:
            extra = (
                " Estoque das variações devolvido."
                if novo_status == Pedido.Status.CANCELADO
                else ""
            )
            self.message_user(
                request,
                f"{atualizados} pedido(s) atualizado(s) para '{novo_status}'.{extra}",
                level=messages.SUCCESS,
            )
        if ignorados:
            resumo = "; ".join(ignorados[:10])
            if len(ignorados) > 10:
                resumo += f" ... (+{len(ignorados) - 10})"
            self.message_user(
                request,
                f"{len(ignorados)} pedido(s) ignorado(s): {resumo}",
                level=messages.WARNING,
            )

    @admin.action(description="Confirmar pedidos selecionados (PENDENTE → CONFIRMADO)")
    def confirmar_pedidos(self, request, queryset):
        self._executar_transicao_em_lote(request, queryset, Pedido.Status.CONFIRMADO)

    @admin.action(description="Marcar como enviado (CONFIRMADO → ENVIADO)")
    def enviar_pedidos(self, request, queryset):
        self._executar_transicao_em_lote(request, queryset, Pedido.Status.ENVIADO)

    @admin.action(description="Marcar como entregue (ENVIADO → ENTREGUE)")
    def entregar_pedidos(self, request, queryset):
        self._executar_transicao_em_lote(request, queryset, Pedido.Status.ENTREGUE)

    @admin.action(
        description="Cancelar pedidos selecionados e devolver estoque (PENDENTE/CONFIRMADO → CANCELADO)"
    )
    def cancelar_pedidos(self, request, queryset):
        self._executar_transicao_em_lote(request, queryset, Pedido.Status.CANCELADO)