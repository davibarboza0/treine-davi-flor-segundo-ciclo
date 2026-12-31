from decimal import Decimal, InvalidOperation

from django.db import transaction
from django.db.models import F, Prefetch, Q
from django.utils import timezone
from django.utils.html import format_html, format_html_join
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.filters import BaseFilterBackend
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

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
from .permissions import IsCliente, IsLojista
from .serializers import (
    CarrinhoSerializer,
    CategoriaSerializer,
    ItemCarrinhoCreateSerializer,
    ItemCarrinhoSerializer,
    ItemCarrinhoUpdateSerializer,
    MetodoPagamentoCreateSerializer,
    MetodoPagamentoSerializer,
    PedidoCreateSerializer,
    PedidoSerializer,
    PedidoStatusUpdateSerializer,
    ProdutoSerializer,
    VariacaoProdutoSerializer,
)


class _CheckoutError(Exception):
    def __init__(self, payload, http_status=status.HTTP_400_BAD_REQUEST):
        self.payload = payload
        self.http_status = http_status
        super().__init__(str(payload))


def _is_lojista(user):
    return bool(
        user
        and user.is_authenticated
        and (
            getattr(user, "role", None) == "lojista"
            or user.is_staff
            or user.is_superuser
        )
    )


def _is_cliente(user):
    return bool(
        user
        and user.is_authenticated
        and getattr(user, "role", None) == "cliente"
        and not user.is_staff
        and not user.is_superuser
    )


def _parse_decimal(raw_value, field_name):
    if raw_value is None:
        return None
    cleaned = raw_value.strip().replace(",", ".")
    if not cleaned:
        return None
    try:
        value = Decimal(cleaned)
    except InvalidOperation:
        raise ValidationError({field_name: "Informe um valor numérico válido."})
    if not value.is_finite():
        raise ValidationError({field_name: "Informe um valor numérico válido."})
    if value < 0:
        raise ValidationError({field_name: "O valor não pode ser negativo."})
    return value


def _limpar_itens_indisponiveis(carrinho=None):
    with transaction.atomic():
        qs = ItemCarrinho.objects.filter(
            Q(variacao__produto__is_active=False)
            | Q(variacao__estoque__lte=0)
            | Q(quantidade__gt=F("variacao__estoque"))
        )
        if carrinho is not None:
            qs = qs.filter(carrinho=carrinho)

        linhas = list(qs.values_list("pk", "carrinho_id"))
        if not linhas:
            return 0

        item_ids = [pk for pk, _ in linhas]
        carrinhos_afetados_ids = list({carrinho_id for _, carrinho_id in linhas})

        deleted_count, _ = ItemCarrinho.objects.filter(pk__in=item_ids).delete()
        Carrinho.objects.filter(pk__in=carrinhos_afetados_ids).update(
            updated_at=timezone.now()
        )
        return deleted_count


def _get_carrinho_com_itens(user):
    carrinho, _ = Carrinho.objects.get_or_create(usuario=user)
    _limpar_itens_indisponiveis(carrinho)
    return Carrinho.objects.prefetch_related(
        Prefetch(
            "itens",
            queryset=ItemCarrinho.objects.select_related(
                "variacao", "variacao__produto"
            ).order_by("created_at", "id"),
        )
    ).get(pk=carrinho.pk)


class ProdutoFilterBackend(BaseFilterBackend):
    def filter_queryset(self, request, queryset, view):
        if getattr(view, "action", None) != "list":
            return queryset

        params = request.query_params

        if _is_lojista(request.user):
            status_param = params.get("status", "").strip().lower()
            if status_param == "active":
                queryset = queryset.filter(is_active=True)
            elif status_param == "inactive":
                queryset = queryset.filter(is_active=False)
            elif status_param:
                raise ValidationError(
                    {"status": "Valor inválido. Use 'active' ou 'inactive'."}
                )

        categoria = params.get("categoria", "").strip()
        if categoria:
            if categoria.isascii() and categoria.isdigit():
                queryset = queryset.filter(categoria_id=int(categoria))
            else:
                queryset = queryset.filter(categoria__slug__iexact=categoria)

        preco_min = _parse_decimal(params.get("preco_min"), "preco_min")
        preco_max = _parse_decimal(params.get("preco_max"), "preco_max")

        if preco_min is not None and preco_max is not None and preco_min > preco_max:
            raise ValidationError(
                {"preco_max": "O preço máximo deve ser maior ou igual ao preço mínimo."}
            )

        if preco_min is not None:
            queryset = queryset.filter(preco__gte=preco_min)

        if preco_max is not None:
            queryset = queryset.filter(preco__lte=preco_max)

        busca = params.get("busca", "").strip()
        if busca:
            queryset = queryset.filter(nome__icontains=busca)

        return queryset

    def to_html(self, request, queryset, view):
        if getattr(view, "action", None) != "list":
            return ""

        params = request.query_params
        is_lojista = _is_lojista(request.user)
        busca = params.get("busca", "")
        categoria_param = params.get("categoria", "").strip()
        categoria_lower = categoria_param.lower()
        categoria_id = (
            int(categoria_param)
            if categoria_param.isascii() and categoria_param.isdigit()
            else None
        )
        preco_min = params.get("preco_min", "")
        preco_max = params.get("preco_max", "")
        status_param = params.get("status", "").strip().lower()

        categorias_qs = Categoria.objects.order_by("nome")
        if not is_lojista:
            categorias_qs = categorias_qs.filter(is_active=True)

        categoria_options = format_html_join(
            "",
            '<option value="{}"{}>{}</option>',
            (
                (
                    cat.slug,
                    " selected"
                    if (
                        categoria_lower == cat.slug.lower()
                        or (categoria_id is not None and categoria_id == cat.id)
                    )
                    else "",
                    f"{cat.nome} (inativa)"
                    if (is_lojista and not cat.is_active)
                    else cat.nome,
                )
                for cat in categorias_qs
            ),
        )

        categoria_field = format_html(
            '<div class="form-group">'
            '<label for="filter-categoria">Categoria</label>'
            '<select id="filter-categoria" name="categoria" class="form-control">'
            '<option value=""{}>Todas</option>'
            "{}"
            "</select>"
            "</div>",
            " selected" if not categoria_param else "",
            categoria_options,
        )

        status_field = ""
        if is_lojista:
            status_field = format_html(
                '<div class="form-group">'
                '<label for="filter-status">Status (lojista)</label>'
                '<select id="filter-status" name="status" class="form-control">'
                '<option value=""{}>Todos</option>'
                '<option value="active"{}>Ativos</option>'
                '<option value="inactive"{}>Inativos</option>'
                "</select>"
                "</div>",
                " selected" if not status_param else "",
                " selected" if status_param == "active" else "",
                " selected" if status_param == "inactive" else "",
            )

        return format_html(
            "<h2>Filtrar produtos</h2>"
            '<form method="get">'
            '<div class="form-group">'
            '<label for="filter-busca">Busca por nome</label>'
            '<input id="filter-busca" type="text" name="busca" value="{}" class="form-control" placeholder="Ex.: camisa">'
            "</div>"
            "{}"
            '<div class="form-group">'
            '<label for="filter-preco-min">Preço mínimo</label>'
            '<input id="filter-preco-min" type="text" name="preco_min" value="{}" class="form-control" placeholder="Ex.: 50">'
            "</div>"
            '<div class="form-group">'
            '<label for="filter-preco-max">Preço máximo</label>'
            '<input id="filter-preco-max" type="text" name="preco_max" value="{}" class="form-control" placeholder="Ex.: 250">'
            "</div>"
            "{}"
            '<button type="submit" class="btn btn-primary">Aplicar filtros</button> '
            '<a href="{}" class="btn btn-default">Limpar</a>'
            "</form>",
            busca,
            categoria_field,
            preco_min,
            preco_max,
            status_field,
            request.path,
        )


class PedidoFilterBackend(BaseFilterBackend):
    def filter_queryset(self, request, queryset, view):
        if getattr(view, "action", None) != "list":
            return queryset

        status_param = request.query_params.get("status", "").strip().upper()
        is_lojista = _is_lojista(request.user)

        if not status_param:
            if is_lojista:
                return queryset.filter(status__in=Pedido.STATUS_ATIVOS).order_by(
                    "created_at", "id"
                )
            return queryset.order_by("-created_at", "-id")

        if status_param == "ATIVOS":
            return queryset.filter(status__in=Pedido.STATUS_ATIVOS).order_by(
                "created_at", "id"
            )

        if status_param == "FINALIZADOS":
            return queryset.filter(status__in=Pedido.STATUS_FINALIZADOS).order_by(
                "-created_at", "-id"
            )

        if status_param == "TODOS":
            return queryset.order_by("-created_at", "-id")

        if status_param in Pedido.Status.values:
            qs = queryset.filter(status=status_param)
            if status_param in Pedido.STATUS_ATIVOS:
                return qs.order_by("created_at", "id")
            return qs.order_by("-created_at", "-id")

        raise ValidationError(
            {
                "status": (
                    "Status inválido. Use PENDENTE, CONFIRMADO, ENVIADO, "
                    "ENTREGUE, CANCELADO, ATIVOS, FINALIZADOS ou TODOS."
                )
            }
        )

    def to_html(self, request, queryset, view):
        if getattr(view, "action", None) != "list":
            return ""

        status_param = request.query_params.get("status", "").strip().upper()
        is_lojista = _is_lojista(request.user)

        if is_lojista:
            opcoes = [
                ("", "Ativos (padrão: Pendente, Confirmado, Enviado)"),
                ("PENDENTE", "PENDENTE"),
                ("CONFIRMADO", "CONFIRMADO"),
                ("ENVIADO", "ENVIADO"),
                ("ENTREGUE", "ENTREGUE"),
                ("CANCELADO", "CANCELADO"),
                ("FINALIZADOS", "Finalizados (Entregue, Cancelado)"),
                ("TODOS", "Todos"),
            ]
        else:
            opcoes = [
                ("", "Todos (padrão)"),
                ("ATIVOS", "Ativos (Pendente, Confirmado, Enviado)"),
                ("PENDENTE", "PENDENTE"),
                ("CONFIRMADO", "CONFIRMADO"),
                ("ENVIADO", "ENVIADO"),
                ("ENTREGUE", "ENTREGUE"),
                ("CANCELADO", "CANCELADO"),
                ("FINALIZADOS", "Finalizados (Entregue, Cancelado)"),
            ]

        options_html = format_html_join(
            "",
            '<option value="{}"{}>{}</option>',
            (
                (valor, " selected" if status_param == valor else "", rotulo)
                for valor, rotulo in opcoes
            ),
        )

        return format_html(
            "<h2>Filtrar pedidos</h2>"
            '<form method="get">'
            '<div class="form-group">'
            '<label for="filter-pedido-status">Status</label>'
            '<select id="filter-pedido-status" name="status" class="form-control">'
            "{}"
            "</select>"
            "</div>"
            '<button type="submit" class="btn btn-primary">Aplicar filtro</button> '
            '<a href="{}" class="btn btn-default">Limpar</a>'
            "</form>",
            options_html,
            request.path,
        )


class ProdutoPagination(PageNumberPagination):
    page_size = 10
    page_size_query_param = "page_size"
    max_page_size = 100


class CategoriaViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Categoria.objects.filter(is_active=True)
    serializer_class = CategoriaSerializer
    permission_classes = [AllowAny]


class ProdutoViewSet(viewsets.ModelViewSet):
    serializer_class = ProdutoSerializer
    pagination_class = ProdutoPagination
    filter_backends = [ProdutoFilterBackend]
    http_method_names = ["get", "post", "put", "patch", "head", "options"]

    def get_queryset(self):
        qs = Produto.objects.select_related("categoria").order_by("-created_at", "-id")
        if not _is_lojista(self.request.user):
            qs = qs.filter(is_active=True)
        return qs

    def get_permissions(self):
        if self.action in ["list", "retrieve"]:
            return [AllowAny()]
        return [IsAuthenticated(), IsLojista()]

    def perform_update(self, serializer):
        produto = serializer.save()
        if not produto.is_active:
            _limpar_itens_indisponiveis()

    def destroy(self, request, *args, **kwargs):
        return Response(
            {"detail": "Exclusão física não permitida. Desative o produto."},
            status=status.HTTP_405_METHOD_NOT_ALLOWED,
        )

    @action(detail=True, methods=["post", "patch"], url_path="toggle-active")
    def toggle_active(self, request, pk=None):
        produto = self.get_object()
        if "is_active" in request.data and isinstance(request.data["is_active"], bool):
            produto.is_active = request.data["is_active"]
        else:
            produto.is_active = not produto.is_active
        produto.save(update_fields=["is_active", "updated_at"])
        if not produto.is_active:
            _limpar_itens_indisponiveis()
        serializer = self.get_serializer(produto)
        return Response(serializer.data, status=status.HTTP_200_OK)


class VariacaoProdutoViewSet(viewsets.ModelViewSet):
    serializer_class = VariacaoProdutoSerializer
    http_method_names = ["get", "post", "put", "patch", "head", "options"]

    def get_queryset(self):
        qs = VariacaoProduto.objects.select_related("produto")

        produto_id = self.request.query_params.get("produto")
        if produto_id:
            if produto_id.isdigit():
                qs = qs.filter(produto_id=int(produto_id))
            else:
                return qs.none()

        if _is_lojista(self.request.user):
            return qs
        return qs.filter(produto__is_active=True, estoque__gt=0)

    def get_permissions(self):
        if self.action in ["list", "retrieve"]:
            return [AllowAny()]
        return [IsAuthenticated(), IsLojista()]

    def perform_update(self, serializer):
        serializer.save()
        _limpar_itens_indisponiveis()

    def destroy(self, request, *args, **kwargs):
        return Response(
            {
                "detail": "Exclusão física não permitida. Para tirar a variação de venda, zere o estoque."
            },
            status=status.HTTP_405_METHOD_NOT_ALLOWED,
        )


class CarrinhoView(APIView):
    permission_classes = [IsAuthenticated, IsCliente]

    def get(self, request, *args, **kwargs):
        carrinho = _get_carrinho_com_itens(request.user)
        serializer = CarrinhoSerializer(carrinho, context={"request": request})
        return Response(serializer.data, status=status.HTTP_200_OK)

    def delete(self, request, *args, **kwargs):
        with transaction.atomic():
            carrinho, _ = Carrinho.objects.get_or_create(usuario=request.user)
            carrinho.itens.all().delete()
            carrinho.save(update_fields=["updated_at"])
        carrinho = _get_carrinho_com_itens(request.user)
        serializer = CarrinhoSerializer(carrinho, context={"request": request})
        return Response(serializer.data, status=status.HTTP_200_OK)


class ItemCarrinhoViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAuthenticated, IsCliente]
    http_method_names = ["get", "post", "put", "patch", "delete", "head", "options"]

    def get_queryset(self):
        return (
            ItemCarrinho.objects.filter(carrinho__usuario=self.request.user)
            .select_related("carrinho", "variacao", "variacao__produto")
            .order_by("created_at", "id")
        )

    def get_serializer_class(self):
        if self.action == "create":
            return ItemCarrinhoCreateSerializer
        if self.action in ["update", "partial_update"]:
            return ItemCarrinhoUpdateSerializer
        return ItemCarrinhoSerializer

    def list(self, request, *args, **kwargs):
        carrinho = Carrinho.objects.filter(usuario=request.user).first()
        if carrinho is not None:
            _limpar_itens_indisponiveis(carrinho)
        return super().list(request, *args, **kwargs)

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        variacao_id = serializer.validated_data["variacao"].pk
        quantidade = serializer.validated_data["quantidade"]

        with transaction.atomic():
            carrinho, _ = Carrinho.objects.get_or_create(usuario=request.user)
            variacao = (
                VariacaoProduto.objects.select_for_update()
                .select_related("produto")
                .get(pk=variacao_id)
            )

            if not variacao.produto.is_active:
                raise ValidationError(
                    {
                        "variacao_id": (
                            "Não é possível adicionar um produto inativo ao carrinho."
                        )
                    }
                )

            if variacao.estoque <= 0:
                raise ValidationError(
                    {"variacao_id": "Esta variação está sem estoque no momento."}
                )

            item = (
                ItemCarrinho.objects.select_for_update()
                .filter(carrinho=carrinho, variacao=variacao)
                .first()
            )

            if item is not None:
                nova_quantidade = item.quantidade + quantidade
                if nova_quantidade > variacao.estoque:
                    raise ValidationError(
                        {
                            "quantidade": (
                                f"Estoque insuficiente. Você já tem {item.quantidade} "
                                f"unidade(s) no carrinho e o estoque disponível é "
                                f"{variacao.estoque}."
                            )
                        }
                    )
                item.quantidade = nova_quantidade
                item.save(update_fields=["quantidade", "updated_at"])
                carrinho.save(update_fields=["updated_at"])
                http_status = status.HTTP_200_OK
            else:
                if quantidade > variacao.estoque:
                    raise ValidationError(
                        {
                            "quantidade": (
                                "Estoque insuficiente. O estoque disponível é "
                                f"{variacao.estoque}."
                            )
                        }
                    )
                item = ItemCarrinho.objects.create(
                    carrinho=carrinho,
                    variacao=variacao,
                    quantidade=quantidade,
                )
                carrinho.save(update_fields=["updated_at"])
                http_status = status.HTTP_201_CREATED

        item = self.get_queryset().get(pk=item.pk)
        output = ItemCarrinhoSerializer(item, context={"request": request})
        return Response(output.data, status=http_status)

    def update(self, request, *args, **kwargs):
        partial = kwargs.pop("partial", False)
        instance = self.get_object()
        serializer = self.get_serializer(instance, data=request.data, partial=partial)
        serializer.is_valid(raise_exception=True)

        if "quantidade" not in serializer.validated_data:
            raise ValidationError({"quantidade": "Informe a nova quantidade."})

        quantidade = serializer.validated_data["quantidade"]

        with transaction.atomic():
            item = (
                ItemCarrinho.objects.select_for_update()
                .select_related("carrinho", "variacao", "variacao__produto")
                .get(pk=instance.pk, carrinho__usuario=request.user)
            )
            variacao = item.variacao

            if not variacao.produto.is_active:
                raise ValidationError(
                    {
                        "detail": (
                            "Este produto está inativo e não pode ter a quantidade "
                            "alterada. Remova o item do carrinho."
                        )
                    }
                )

            if variacao.estoque <= 0:
                raise ValidationError(
                    {
                        "quantidade": (
                            "Esta variação está sem estoque no momento. "
                            "Remova o item do carrinho."
                        )
                    }
                )

            if quantidade > variacao.estoque:
                raise ValidationError(
                    {
                        "quantidade": (
                            "Estoque insuficiente. O estoque disponível é "
                            f"{variacao.estoque}."
                        )
                    }
                )

            item.quantidade = quantidade
            item.save(update_fields=["quantidade", "updated_at"])
            item.carrinho.save(update_fields=["updated_at"])

        item = self.get_queryset().get(pk=item.pk)
        output = ItemCarrinhoSerializer(item, context={"request": request})
        return Response(output.data, status=status.HTTP_200_OK)

    def perform_destroy(self, instance):
        carrinho = instance.carrinho
        instance.delete()
        carrinho.save(update_fields=["updated_at"])


class MetodoPagamentoViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAuthenticated, IsCliente]
    http_method_names = ["get", "post", "delete", "head", "options"]

    def get_queryset(self):
        return MetodoPagamento.objects.filter(
            usuario=self.request.user,
            is_active=True,
        ).order_by("-created_at", "-id")

    def get_serializer_class(self):
        if self.action == "create":
            return MetodoPagamentoCreateSerializer
        return MetodoPagamentoSerializer

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        metodo = serializer.save(usuario=request.user)
        output = MetodoPagamentoSerializer(metodo, context={"request": request})
        return Response(output.data, status=status.HTTP_201_CREATED)

    def perform_destroy(self, instance):
        instance.is_active = False
        instance.save(update_fields=["is_active", "updated_at"])


class PedidoViewSet(viewsets.ModelViewSet):
    filter_backends = [PedidoFilterBackend]
    http_method_names = ["get", "post", "patch", "head", "options"]

    def get_permissions(self):
        if self.action == "create":
            return [IsAuthenticated(), IsCliente()]
        if self.action == "partial_update":
            return [IsAuthenticated(), IsLojista()]
        return [IsAuthenticated()]

    def get_queryset(self):
        base_qs = (
            Pedido.objects.select_related("usuario")
            .prefetch_related(
                Prefetch(
                    "itens",
                    queryset=ItemPedido.objects.select_related("variacao").order_by("id"),
                )
            )
            .order_by("-created_at", "-id")
        )
        user = self.request.user
        if not user or not user.is_authenticated:
            return base_qs.none()
        if _is_lojista(user):
            return base_qs
        if _is_cliente(user):
            return base_qs.filter(usuario=user)
        return base_qs.none()

    def get_serializer_class(self):
        if self.action == "create":
            return PedidoCreateSerializer
        if self.action == "partial_update":
            return PedidoStatusUpdateSerializer
        return PedidoSerializer

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        endereco = serializer.validated_data["endereco"]
        metodo_pagamento_id = serializer.validated_data["metodo_pagamento"].pk

        try:
            with transaction.atomic():
                carrinho = Carrinho.objects.filter(usuario=request.user).first()
                if carrinho is None:
                    raise _CheckoutError({"detail": "O carrinho está vazio."})

                itens_carrinho = list(
                    ItemCarrinho.objects.select_related(
                        "variacao", "variacao__produto"
                    )
                    .filter(carrinho=carrinho)
                    .order_by("variacao_id", "id")
                )
                if not itens_carrinho:
                    raise _CheckoutError({"detail": "O carrinho está vazio."})

                metodo_pagamento = (
                    MetodoPagamento.objects.select_for_update()
                    .filter(
                        pk=metodo_pagamento_id,
                        usuario=request.user,
                        is_active=True,
                    )
                    .first()
                )
                if metodo_pagamento is None:
                    raise _CheckoutError(
                        {
                            "payment_method_id": [
                                "Método de pagamento inválido ou não pertence ao usuário."
                            ]
                        }
                    )

                variacao_ids = sorted({item.variacao_id for item in itens_carrinho})
                variacoes_locked = {
                    v.pk: v
                    for v in VariacaoProduto.objects.select_for_update()
                    .select_related("produto")
                    .filter(pk__in=variacao_ids)
                    .order_by("pk")
                }

                erros_itens = []
                itens_pedido_dados = []
                total = Decimal("0.00")

                for item in itens_carrinho:
                    variacao = variacoes_locked.get(item.variacao_id)
                    if variacao is None:
                        erros_itens.append(
                            {
                                "item_carrinho_id": item.pk,
                                "variacao_id": item.variacao_id,
                                "motivo": "Variação não encontrada.",
                            }
                        )
                        continue

                    if not variacao.produto.is_active:
                        erros_itens.append(
                            {
                                "item_carrinho_id": item.pk,
                                "variacao_id": variacao.pk,
                                "produto_nome": variacao.produto.nome,
                                "tamanho": variacao.tamanho,
                                "cor": variacao.cor,
                                "quantidade_solicitada": item.quantidade,
                                "estoque_disponivel": variacao.estoque,
                                "motivo": "Produto inativo no momento.",
                            }
                        )
                        continue

                    updated = VariacaoProduto.objects.filter(
                        pk=variacao.pk,
                        estoque__gte=item.quantidade,
                    ).update(estoque=F("estoque") - item.quantidade)

                    if updated == 0:
                        estoque_atual = (
                            VariacaoProduto.objects.filter(pk=variacao.pk)
                            .values_list("estoque", flat=True)
                            .first()
                            or 0
                        )
                        erros_itens.append(
                            {
                                "item_carrinho_id": item.pk,
                                "variacao_id": variacao.pk,
                                "produto_nome": variacao.produto.nome,
                                "tamanho": variacao.tamanho,
                                "cor": variacao.cor,
                                "quantidade_solicitada": item.quantidade,
                                "estoque_disponivel": estoque_atual,
                                "motivo": (
                                    "Variação sem estoque no momento."
                                    if estoque_atual <= 0
                                    else "Estoque insuficiente."
                                ),
                            }
                        )
                        continue

                    preco_unitario = variacao.produto.preco
                    subtotal = (preco_unitario * item.quantidade).quantize(
                        Decimal("0.01")
                    )
                    total += subtotal
                    itens_pedido_dados.append(
                        {
                            "variacao": variacao,
                            "produto_nome": variacao.produto.nome,
                            "tamanho": variacao.tamanho,
                            "cor": variacao.cor,
                            "preco_unitario": preco_unitario,
                            "quantidade": item.quantidade,
                        }
                    )

                if erros_itens:
                    raise _CheckoutError(
                        {
                            "detail": (
                                "Não foi possível finalizar o pedido porque há itens "
                                "indisponíveis ou sem estoque."
                            ),
                            "itens": erros_itens,
                        }
                    )

                item_ids = [item.pk for item in itens_carrinho]
                deleted_count, _ = ItemCarrinho.objects.filter(
                    carrinho=carrinho,
                    pk__in=item_ids,
                ).delete()
                if deleted_count != len(item_ids):
                    raise _CheckoutError(
                        {
                            "detail": (
                                "O carrinho foi alterado durante o checkout. "
                                "Revise os itens e tente novamente."
                            )
                        },
                        http_status=status.HTTP_409_CONFLICT,
                    )

                carrinho.save(update_fields=["updated_at"])
                _limpar_itens_indisponiveis()

                pedido = Pedido.objects.create(
                    usuario=request.user,
                    status=Pedido.Status.PENDENTE,
                    total=total.quantize(Decimal("0.01")),
                    endereco_cep=endereco["cep"],
                    endereco_rua=endereco["rua"],
                    endereco_numero=endereco["numero"],
                    endereco_bairro=endereco["bairro"],
                    endereco_cidade=endereco["cidade"],
                    endereco_uf=endereco["uf"],
                    metodo_pagamento=metodo_pagamento,
                    pagamento_tipo=metodo_pagamento.tipo,
                    pagamento_ultimos_4_digitos=metodo_pagamento.ultimos_4_digitos,
                )

                ItemPedido.objects.bulk_create(
                    [
                        ItemPedido(pedido=pedido, **dados)
                        for dados in itens_pedido_dados
                    ]
                )
        except _CheckoutError as exc:
            return Response(exc.payload, status=exc.http_status)

        pedido = self.get_queryset().get(pk=pedido.pk)
        output = PedidoSerializer(pedido, context={"request": request})
        return Response(output.data, status=status.HTTP_201_CREATED)

    def partial_update(self, request, *args, **kwargs):
        instance = self.get_object()
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        novo_status = serializer.validated_data["status"]

        try:
            with transaction.atomic():
                pedido = Pedido.objects.select_for_update().get(pk=instance.pk)
                status_atual = pedido.status
                permitidos = Pedido.TRANSICOES_VALIDAS.get(status_atual, ())

                if novo_status not in permitidos:
                    permitidos_texto = (
                        ", ".join(permitidos)
                        if permitidos
                        else "nenhuma (status final)"
                    )
                    raise _CheckoutError(
                        {
                            "status": [
                                f"Transição inválida: não é possível alterar o pedido "
                                f"de '{status_atual}' para '{novo_status}'. "
                                f"Transições permitidas a partir de '{status_atual}': "
                                f"{permitidos_texto}."
                            ]
                        },
                        http_status=status.HTTP_400_BAD_REQUEST,
                    )

                updated = Pedido.objects.filter(
                    pk=pedido.pk,
                    status=status_atual,
                ).update(
                    status=novo_status,
                    updated_at=timezone.now(),
                )

                if updated == 0:
                    raise _CheckoutError(
                        {
                            "detail": (
                                "O status deste pedido foi alterado por outra "
                                "requisição. Recarregue o pedido e tente novamente."
                            )
                        },
                        http_status=status.HTTP_409_CONFLICT,
                    )

                if novo_status == Pedido.Status.CANCELADO:
                    itens = list(
                        ItemPedido.objects.filter(pedido_id=pedido.pk).values(
                            "variacao_id", "quantidade"
                        )
                    )
                    qtd_por_variacao = {}
                    for item in itens:
                        vid = item["variacao_id"]
                        qtd_por_variacao[vid] = (
                            qtd_por_variacao.get(vid, 0) + item["quantidade"]
                        )

                    variacao_ids = sorted(qtd_por_variacao.keys())
                    if variacao_ids:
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
        except _CheckoutError as exc:
            return Response(exc.payload, status=exc.http_status)

        pedido = self.get_queryset().get(pk=instance.pk)
        output = PedidoSerializer(pedido, context={"request": request})
        return Response(output.data, status=status.HTTP_200_OK)