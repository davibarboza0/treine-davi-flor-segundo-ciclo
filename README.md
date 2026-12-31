# API segundo ciclo (Davi Flor API)

API REST desenvolvida em **Django** e **Django REST Framework** para um e-commerce no mercado brasileiro, cobrindo autenticação, recuperação de senha, catálogo com variações e estoque, carrinho, checkout com snapshots, gerenciamento de pedidos pelo lojista e métodos de pagamento simulados (sem integração com gateway).

## Casos de uso implementados (UC01–UC09)

Todos os 9 casos de uso do ciclo estão concluídos:

* **UC01 – Cadastro e Autenticação (`users`):** gestão de contas e autenticação com perfis (`cliente` e `lojista`), incluindo validações de CPF e idade mínima.
* **UC02 – Recuperação de Senha (`users`):** fluxo de redefinição de senha (coberto pelos testes em `tests/test_auth_and_reset.py`).
* **UC03 – Gerenciamento de Produtos (`store`):** cadastro e manutenção de `Categoria` (`nome`, `slug`, `is_active`) e `Produto` (`nome`, `descricao`, `preco` maior que zero, `imagem`, `imagem_url`, `categoria` ativa e `is_active`).
* **UC04 – Gerenciamento de Variações e Estoque (`store`):** gestão de `VariacaoProduto` (`tamanho`, `cor` e `estoque` inteiro não negativo, sem casas decimais e sem duplicidade de tamanho/cor para o mesmo produto).
* **UC05 – Navegação e Busca de Produtos (`store`):** listagem e consulta do catálogo de produtos e variações.
* **UC06 – Gerenciamento de Carrinho (`store`):** adição, atualização e remoção de itens por variação (apenas produtos ativos e com estoque), quantidade inteira mínima `1`, cálculo de subtotal/total, flags de disponibilidade (`disponivel`, `aviso` e `possui_indisponiveis`) e limpeza automática quando um produto é desativado ou o estoque muda.
* **UC07 – Realização de Pedido (`store`):** checkout com validação de endereço brasileiro (CEP de 8 dígitos nos formatos `00000000` ou `00000-000` e UF válida), escolha de método de pagamento ativo do próprio usuário e gravação de snapshots de endereço, pagamento e itens no pedido.
* **UC08 – Gerenciamento de Pedidos (Lojista) (`store`):** ciclo de 5 status (`PENDENTE`, `CONFIRMADO`, `ENVIADO`, `ENTREGUE`, `CANCELADO`) com transições estritas, fila padrão de pedidos ativos ordenados dos mais antigos para os mais novos, filtros por status e cancelamento atômico com devolução única de estoque.
* **UC09 – Gerenciamento de Métodos de Pagamento (`store`):** cadastro, listagem e remoção lógica de métodos (`CREDITO`, `DEBITO` e `PIX`), com bloqueio de número completo de cartão, CVV/código de segurança e campos extras, além de isolamento total por cliente.

## Painel Django Admin (`/admin/`)

* **Categorias:** preenchimento automático do `slug` a partir do nome.
* **Produtos e Variações:** variações editáveis inline na tela do produto; ao desativar um produto ou alterar o estoque, os itens indisponíveis são removidos automaticamente dos carrinhos.
* **Carrinhos:** visualização com total de itens, total em `R$`, busca por e-mail e itens inline com subtotal somente leitura.
* **Métodos de Pagamento:** filtros por tipo e `is_active`, validação dos últimos 4 dígitos (obrigatórios para crédito/débito, proibidos para `PIX` e bloqueio de número completo no apelido) e ação em lote para desativação lógica.
* **Pedidos:** ordenados dos mais antigos para os mais novos, sem adição nem exclusão física; snapshots de endereço, pagamento e itens bloqueados como somente leitura; dropdown de `status` restrito às transições válidas (travado em `ENTREGUE` e `CANCELADO`); e 4 ações em lote (`Confirmar`, `Enviar`, `Entregar` e `Cancelar e devolver estoque`) com execução atômica.

## Estrutura do projeto

```text
.
├── core/                  # Módulo base do projeto
├── setup/                 # Configurações, URLs principais e WSGI
├── store/                 # Catálogo, variações, carrinho, pedidos, pagamentos e admin
│   ├── management/
│   ├── migrations/
│   ├── admin.py
│   ├── models.py
│   ├── permissions.py
│   ├── serializers.py
│   ├── urls.py
│   └── views.py
├── users/                 # Cadastro, autenticação, recuperação de senha e validações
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

### 1. Criar e ativar o ambiente virtual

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

Instale o Django, o Django REST Framework e as demais dependências utilizadas pelo projeto (ou use `pip install -r requirements.txt` caso o arquivo seja gerado e versionado no repositório).

### 3. Configurar variáveis de ambiente

Copie `.env.example` para `.env` e ajuste os valores locais:

**Windows (PowerShell):**

```powershell
Copy-Item .env.example .env
```

**Linux / macOS:**

```bash
cp .env.example .env
```

### 4. Aplicar migrações e iniciar o servidor

```bash
python manage.py migrate
python manage.py createsuperuser
python manage.py check
python manage.py runserver
```

Endereços principais:
* **Painel Admin:** `http://127.0.0.1:8000/admin/`
* **Login da Browsable API (DRF):** `http://127.0.0.1:8000/api-auth/login/`

## Endpoints confirmados

> As rotas de usuários, autenticação, recuperação de senha, categorias, produtos, variações e carrinho (`UC01`–`UC06`) podem ser consultadas diretamente em `users/urls.py` e `store/urls.py`.

| Caso de uso | Endpoint | Métodos | Acesso |
| :--- | :--- | :--- | :--- |
| UC07 / UC08 | `/api/orders/` | `GET`, `POST` | Autenticado (conforme perfil e filtros) |
| UC08 | `/api/orders/{id}/` | `GET`, `PATCH` | `PATCH` restrito a lojista (`role="lojista"`, `is_staff` ou `is_superuser`) |
| UC09 | `/api/payment-methods/` | `GET`, `POST` | Cliente autenticado (apenas os próprios métodos ativos) |
| UC09 | `/api/payment-methods/{id}/` | `GET`, `DELETE` | Cliente autenticado (outro usuário recebe `404`) |

## Regras de negócio — Pedidos (UC07–UC08)

### Filtros em `GET /api/orders/`

Sem parâmetro `status`, a lista retorna apenas os pedidos ativos (`PENDENTE`, `CONFIRMADO` e `ENVIADO`), ordenados do mais antigo para o mais novo.

* `?status=PENDENTE`
* `?status=CONFIRMADO`
* `?status=ENVIADO`
* `?status=ENTREGUE`
* `?status=CANCELADO`
* `?status=FINALIZADOS`
* `?status=TODOS`

### Criação de pedido (`POST /api/orders/`)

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

### Transições de status (`PATCH /api/orders/{id}/`)

Envie apenas o campo `status` (aceita maiúsculas ou minúsculas):

```json
{
  "status": "CONFIRMADO"
}
```

| Status atual | Transições permitidas | Observação |
| :--- | :--- | :--- |
| `PENDENTE` | `CONFIRMADO`, `CANCELADO` | Estado inicial; cancelar devolve o estoque |
| `CONFIRMADO` | `ENVIADO`, `CANCELADO` | Confirmação manual de pagamento; cancelar ainda devolve o estoque |
| `ENVIADO` | `ENTREGUE` | Não permite mais cancelamento |
| `ENTREGUE` | *(nenhuma)* | Status final |
| `CANCELADO` | *(nenhuma)* | Status final |

* Qualquer outra transição (pular etapa, voltar ou repetir o mesmo status) ou valor inválido retorna `400 Bad Request`.
* Cliente tentando alterar status recebe `403 Forbidden`; usuário sem login recebe `401 Unauthorized`.
* No cancelamento, a operação usa `transaction.atomic()` e `select_for_update()`, devolvendo o estoque das variações via `F("estoque") + quantidade` uma única vez (conflitos simultâneos retornam `409 Conflict`).
* O serializer de atualização aceita apenas `status`, mantendo endereço, total e itens inalterados.

## Regras de negócio — Métodos de pagamento (UC09)

* **Dados salvos:** apenas `tipo` (`CREDITO`, `DEBITO` ou `PIX`), `apelido` opcional e `ultimos_4_digitos` (somente para cartão).
* **Cartão (`CREDITO` / `DEBITO`):** exige exatamente 4 dígitos numéricos em `ultimos_4_digitos`.
* **`PIX`:** não aceita `ultimos_4_digitos`.
* **Bloqueio de dados sensíveis:** número completo de cartão (13+ dígitos ou campos como `numero_cartao`, `card_number`, `pan`), CVV (`cvv`, `cvc`, `codigo_seguranca`, etc.) e qualquer campo extra retornam `400 Bad Request` sem gravar no banco.
* **Isolamento e histórico:** acessar ou remover método de outro usuário retorna `404 Not Found`. A remoção (`DELETE`) realiza desativação lógica (`is_active=False`), preservando os dados copiados nos pedidos já realizados.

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