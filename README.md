# API segundo ciclo (Davi Flor API)

API REST desenvolvida em **Django** e **Django REST Framework** para um e-commerce, cobrindo autenticação de usuários, catálogo com variações, carrinho, checkout com snapshots, gerenciamento de pedidos e métodos de pagamento simulados (sem integração com gateway).

## Funcionalidades implementadas

* **Usuários e autenticação (`users`):** cadastro/login com perfis (`cliente` e `lojista`), validação de CPF e idade mínima, além de redefinição de senha.
* **UC05 — Catálogo (`store`):** categorias, produtos e variações (`tamanho`, `cor` e `estoque`).
* **UC06 — Carrinho (`store`):** gestão de itens por variação com validação de quantidade inteira mínima (`1`), cálculo de subtotal/total, aviso de indisponibilidade e limpeza automática quando um produto é desativado ou o estoque é alterado.
* **UC07 — Checkout e criação de pedidos (`store`):** endereço de entrega no padrão brasileiro (validação de CEP com 8 dígitos e UF válida) e gravação de snapshots de endereço, pagamento e itens no pedido.
* **UC08 — Gerenciamento de pedidos (`store`):** fluxo de 5 status com regras estritas de transição, fila padrão de pedidos ativos ordenados dos mais antigos para os mais novos, filtros por status e cancelamento atômico com devolução única de estoque.
* **UC09 — Métodos de pagamento (`store`):** cadastro, listagem e remoção lógica de métodos (`CREDITO`, `DEBITO` e `PIX`), com bloqueio de número completo de cartão, CVV/código de segurança e campos extras.
* **Painel Django Admin (`/admin/`):**
  * Variações editáveis inline em `Produto` e limpeza automática de carrinhos ao salvar alterações de disponibilidade ou estoque.
  * Visualização de `Carrinho` com itens e subtotais inline.
  * Gestão de `MetodoPagamento` com validação dos últimos 4 dígitos e ação em lote de desativação lógica.
  * Gestão de `Pedido` com snapshots somente leitura (sem criação nem exclusão física), dropdown de status restrito às transições permitidas e ações em lote com devolução atômica de estoque ao cancelar.

## Estrutura do projeto

```text
.
├── core/                  # Módulo base do projeto
├── setup/                 # Configurações, URLs principais e WSGI
├── store/                 # Catálogo, carrinho, pedidos, pagamentos e admin
│   ├── management/
│   ├── migrations/
│   ├── admin.py
│   ├── models.py
│   ├── permissions.py
│   ├── serializers.py
│   ├── urls.py
│   └── views.py
├── users/                 # Usuários, validações e autenticação
│   ├── management/commands/
│   ├── migrations/
│   ├── admin.py
│   ├── apps.py
│   ├── models.py
│   ├── serializers.py
│   ├── urls.py
│   ├── validators.py
│   └── views.py
├── tests/
│   └── test_auth_and_reset.py
├── .env.example
├── .gitignore
├── manage.py
└── README.md
```

## Como executar localmente

### 1. Clonar e ativar o ambiente virtual

**Windows (PowerShell):**

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
```

**Linux / macOS:**

```bash
python -m venv venv
source venv/bin/activate
```

### 2. Instalar dependências

Instale o Django, o Django REST Framework e demais pacotes definidos no projeto (ou utilize `pip install -r requirements.txt` caso o arquivo seja adicionado ao repositório).

### 3. Configurar variáveis de ambiente

Copie o arquivo de exemplo e ajuste os valores locais:

**Windows (PowerShell):**

```powershell
Copy-Item .env.example .env
```

**Linux / macOS:**

```bash
cp .env.example .env
```

### 4. Aplicar migrações e subir o servidor

```bash
python manage.py migrate
python manage.py createsuperuser
python manage.py check
python manage.py runserver
```

Acesse:
* **Painel Admin:** `http://127.0.0.1:8000/admin/`
* **Login da Browsable API (DRF):** `http://127.0.0.1:8000/api-auth/login/`

## Principais endpoints documentados

> As demais rotas de usuários, categorias, produtos e carrinho podem ser consultadas em `users/urls.py` e `store/urls.py`.

| Recurso | Endpoint | Métodos | Acesso |
| :--- | :--- | :--- | :--- |
| Variações | `/api/variacoes/` e `/api/variacoes/{id}/` | Conferir `store/views.py` | Conforme permissão do catálogo |
| Métodos de pagamento | `/api/payment-methods/` e `/api/payment-methods/{id}/` | `GET`, `POST`, `DELETE` | Cliente autenticado (apenas os próprios métodos) |
| Pedidos (listagem e criação) | `/api/orders/` | `GET`, `POST` | Autenticado (filtros e gestão conforme perfil) |
| Pedido (detalhe e status) | `/api/orders/{id}/` | `GET`, `PATCH` | `PATCH` restrito a lojista (`role="lojista"`, `is_staff` ou `is_superuser`) |

## Regras de negócio — Pedidos (UC08)

### Filtros em `GET /api/orders/`

Sem filtro, a listagem retorna apenas os pedidos ativos (`PENDENTE`, `CONFIRMADO` e `ENVIADO`), ordenados do mais antigo para o mais novo.

* `?status=PENDENTE`
* `?status=CONFIRMADO`
* `?status=ENVIADO`
* `?status=ENTREGUE`
* `?status=CANCELADO`
* `?status=FINALIZADOS`
* `?status=TODOS`

### Transições de status em `PATCH /api/orders/{id}/`

Envie apenas o campo `status` (aceita maiúsculas ou minúsculas):

```json
{
  "status": "CONFIRMADO"
}
```

| Status atual | Transições permitidas | Observação |
| :--- | :--- | :--- |
| `PENDENTE` | `CONFIRMADO`, `CANCELADO` | Estado inicial; cancelar devolve o estoque |
| `CONFIRMADO` | `ENVIADO`, `CANCELADO` | Pagamento confirmado manualmente; cancelar ainda devolve o estoque |
| `ENVIADO` | `ENTREGUE` | Não permite mais cancelamento |
| `ENTREGUE` | *(nenhuma)* | Status final |
| `CANCELADO` | *(nenhuma)* | Status final |

* Transições fora da tabela (pular etapa, voltar ou repetir o mesmo status) retornam `400 Bad Request`.
* O cancelamento utiliza `transaction.atomic()` e `select_for_update()`, restaurando o estoque das variações via `F("estoque") + quantidade` uma única vez. Alterações simultâneas retornam `409 Conflict`.

### Exemplo de criação de pedido (`POST /api/orders/`)

```json
{
  "endereco": {
    "cep": "59000-000",
    "rua": "Rua das Flores",
    "numero": "123",
    "bairro": "Centro",
    "cidade": "Natal",
    "uf": "RN"
  },
  "payment_method_id": 1
}
```

## Regras de negócio — Métodos de pagamento (UC09)

* **Campos permitidos:** `tipo` (`CREDITO`, `DEBITO` ou `PIX`), `apelido` (opcional) e `ultimos_4_digitos`.
* **Cartão (`CREDITO` / `DEBITO`):** exige exatamente 4 dígitos numéricos em `ultimos_4_digitos`.
* **`PIX`:** não aceita valor em `ultimos_4_digitos`.
* **Segurança:** o envio de número completo de cartão (13+ dígitos ou campos como `card_number`/`numero_cartao`/`pan`), CVV (`cvv`/`cvc`/`codigo_seguranca`) ou qualquer campo extra retorna `400 Bad Request` sem gravar nada.
* **Isolamento e histórico:** acessar ou remover métodos de outro usuário retorna `404 Not Found`. O `DELETE` apenas desativa o método (`is_active=False`), preservando os dados copiados nos pedidos já criados.

### Exemplos de cadastro (`POST /api/payment-methods/`)

**Cartão:**

```json
{
  "tipo": "CREDITO",
  "apelido": "Nubank final 4242",
  "ultimos_4_digitos": "4242"
}
```

**PIX:**

```json
{
  "tipo": "PIX",
  "apelido": "Meu Pix"
}
```

## Testes e verificação

```bash
python manage.py check
python manage.py test
```