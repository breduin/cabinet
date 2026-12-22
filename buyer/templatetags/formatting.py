"""Форматирование денег и количеств для шаблонов."""
from decimal import Decimal, InvalidOperation

from django import template

register = template.Library()


def _to_decimal(value) -> Decimal | None:
    if value is None or value == "":
        return None
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None


def _format_number(amount: Decimal, always_cents: bool = False) -> str:
    quantized = amount.quantize(Decimal("0.01"))
    sign = "-" if quantized < 0 else ""
    quantized = abs(quantized)
    whole = int(quantized)
    cents = int((quantized - whole) * 100)
    grouped = f"{whole:,}".replace(",", " ")
    if always_cents or cents:
        return f"{sign}{grouped},{cents:02d}"
    return f"{sign}{grouped}"


@register.filter
def rub(value):
    """Сумма в рублях: «131 786 ₽», при копейках — «1 234,50 ₽»."""
    amount = _to_decimal(value)
    if amount is None:
        return "—"
    return f"{_format_number(amount)} ₽"


@register.filter
def money2(value):
    """Сумма для документов: всегда с двумя знаками — «131 786,00»."""
    amount = _to_decimal(value)
    if amount is None:
        return "—"
    return _format_number(amount, always_cents=True)


@register.filter
def qty(value):
    """Количество без лишних нулей: 40 → «40», 2.50 → «2,50»."""
    amount = _to_decimal(value)
    if amount is None:
        return "—"
    if amount == amount.to_integral_value():
        return str(int(amount))
    return _format_number(amount)
