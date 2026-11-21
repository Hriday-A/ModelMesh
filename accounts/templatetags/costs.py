"""{{ log|cost }} shows a request's cost in the provider's own unit.

Lumen bills in coins, the mock is free and other providers bill in US dollars.
Other apps can load it too: {% load costs %} then {{ log|cost }} for a RequestLog,
or {{ amount|cost:"lumen" }} for a plain number.
"""

from decimal import Decimal, InvalidOperation

from django import template

register = template.Library()

COIN_PROVIDERS = {"lumen"}


@register.filter
def cost(value, provider=""):
    if hasattr(value, "cost_usd"):
        amount, provider = value.cost_usd, value.provider
    else:
        amount = value
    try:
        amount = Decimal(amount or 0)
    except (InvalidOperation, TypeError, ValueError):
        return "—"
    if not provider and not amount:
        return "—"  # Failed requests have no provider and cost nothing.
    if provider == "mock":
        return "free"
    if provider in COIN_PROVIDERS:
        return f"{amount:.6f} coins"
    return f"${amount:.6f}"
