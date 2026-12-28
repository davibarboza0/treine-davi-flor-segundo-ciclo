import re
from datetime import date

from django.core.exceptions import ValidationError
from django.utils import timezone

CPF_FORMAT_RE = re.compile(r"^(?:\d{11}|\d{3}\.\d{3}\.\d{3}-\d{2})$")


def normalizar_cpf(value: str) -> str:
    return re.sub(r"\D", "", value)


def validar_cpf(value: str) -> str:
    if not isinstance(value, str):
        raise ValidationError("Informe um CPF válido.")

    raw = value.strip()
    if not raw:
        raise ValidationError("O CPF não pode ficar em branco.")

    if not CPF_FORMAT_RE.fullmatch(raw):
        raise ValidationError(
            "Formato de CPF inválido. Use 000.000.000-00 ou 00000000000."
        )

    cpf = normalizar_cpf(raw)

    if len(set(cpf)) == 1:
        raise ValidationError("CPF inválido.")

    soma_1 = sum(int(cpf[i]) * (10 - i) for i in range(9))
    resto_1 = (soma_1 * 10) % 11
    digito_1 = 0 if resto_1 == 10 else resto_1
    if digito_1 != int(cpf[9]):
        raise ValidationError("CPF inválido.")

    soma_2 = sum(int(cpf[i]) * (11 - i) for i in range(10))
    resto_2 = (soma_2 * 10) % 11
    digito_2 = 0 if resto_2 == 10 else resto_2
    if digito_2 != int(cpf[10]):
        raise ValidationError("CPF inválido.")

    return cpf


def validar_idade_minima(data_nascimento: date, idade_minima: int = 18) -> date:
    if data_nascimento is None:
        raise ValidationError("A data de nascimento é obrigatória.")

    hoje = timezone.localdate()

    if data_nascimento > hoje:
        raise ValidationError("A data de nascimento não pode estar no futuro.")

    idade = hoje.year - data_nascimento.year - (
        (hoje.month, hoje.day) < (data_nascimento.month, data_nascimento.day)
    )

    if idade < idade_minima:
        raise ValidationError(
            f"É necessário ter pelo menos {idade_minima} anos para acessar o site."
        )

    return data_nascimento