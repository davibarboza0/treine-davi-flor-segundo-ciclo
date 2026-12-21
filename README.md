# new_style_api — Auth & Recuperação de Senha

## Atores
- Cliente
- Lojista

## Regras de negócio (Auth / Cadastro / Login)
- E-mail único (`email` case-insensitive / `EmailField(unique=True)`).
- Senha sempre criptografada com hash (`set_password` / `make_password`).
- JWT com expiração configurável via `SimpleJWT`.
- Cadastro público (`POST /api/auth/cadastro/`) cria **sempre** com papel `cliente` (qualquer `role`/`papel` enviado no corpo é ignorado).
- Contas de `lojista` são criadas via comando/seed:
  ```powershell
  py manage.py seed_lojista --email lojista@newstyle.local --password "SenhaForte!123"
  ```

## Endpoints
- `POST /api/auth/cadastro/`
- `POST /api/auth/login/`
- `POST /api/auth/refresh/`
- `GET /api/auth/me/`
- `POST /api/auth/forgot-password/`
- `POST /api/auth/reset-password/`
