"""Usage numbers for the analytics pages, and the limits and cache that run_prompt() applies.

Everything is computed from accounts.RequestLog, so it works across server threads,
workers and restarts without extra infrastructure such as Redis.
"""

import logging
import math
from datetime import datetime, time, timedelta
from decimal import Decimal

from django.db.models import Avg, Count, Q, Sum
from django.db.models.functions import TruncDate
from django.utils import timezone

from accounts.templatetags.costs import cost

from .models import UsageLimit

logger = logging.getLogger(__name__)

RANGE_CHOICES = [(7, "Last 7 days"), (30, "Last 30 days"), (90, "Last 90 days")]
RATE_WINDOW = timedelta(minutes=1)
# Every model the router uses is on UIUC Lumen, which bills in coins, so totals and the budget
# are shown in coins. ponytail: one unit for all totals; mixed providers would need a total per unit.
TOTALS_PROVIDER = "lumen"


def range_start(days):
    """First day of a range that ends today: 7 days is today and the 6 days before it."""
    return timezone.localdate() - timedelta(days=days - 1)


def logs_in_range(user, days):
    return user.request_logs.filter(created_at__date__gte=range_start(days))


def month_start():
    """Midnight on the first day of this month, in the server's time zone (UTC)."""
    return timezone.make_aware(datetime.combine(timezone.localdate().replace(day=1), time.min))


def month_logs(user):
    """The user's requests since the first day of this month.

    A datetime range rather than a __date lookup, so the database can use the
    (user, created_at) index: check_budget() runs this on every prompt.
    """
    return user.request_logs.filter(created_at__gte=month_start())


def percent(part, whole):
    return round(100 * part / whole) if whole else 0


def usage_summary(user, days):
    """Tiles and chart data for the usage dashboard (Screen 13)."""
    logs = logs_in_range(user, days)
    totals = logs.aggregate(
        requests=Count("id"),
        cached=Count("id", filter=Q(status="cached")),
        cost=Sum("cost_usd"),
        avg_latency=Avg("latency_ms"),
    )

    counts = {
        row["day"]: row["requests"]
        for row in logs.annotate(day=TruncDate("created_at")).values("day").annotate(requests=Count("id"))
    }
    peak = max(counts.values(), default=0)
    first_day = range_start(days)
    per_day = []
    for offset in range(days):
        day = first_day + timedelta(days=offset)
        requests = counts.get(day, 0)
        per_day.append({"day": day, "requests": requests, "height": percent(requests, peak)})

    per_model = list(
        logs.exclude(model_used="")
        .values("model_used", "provider")
        .annotate(requests=Count("id"), cost=Sum("cost_usd"))
        .order_by("-cost", "-requests")
    )
    top_cost = max((row["cost"] for row in per_model), default=0)
    for row in per_model:
        row["width"] = percent(row["cost"], top_cost)

    return {
        "requests": totals["requests"],
        "cost": totals["cost"] or Decimal("0"),
        "provider": TOTALS_PROVIDER,
        "avg_latency_ms": round(totals["avg_latency"] or 0),
        "cache_hit_rate": percent(totals["cached"], totals["requests"]),
        "per_day": per_day,
        "first_day": first_day,
        "last_day": timezone.localdate(),
        "per_model": per_model,
    }


def month_summary(user, budget):
    """This month's spending against the budget, and cache hits (Screen 14)."""
    totals = month_logs(user).aggregate(
        requests=Count("id"),
        hits=Count("id", filter=Q(status="cached")),
        paid=Count("id", filter=Q(status="success")),
        spend=Sum("cost_usd"),
    )
    spend = totals["spend"] or Decimal("0")
    average_paid = spend / totals["paid"] if totals["paid"] else Decimal("0")
    return {
        "spend": spend,
        "budget": budget,
        "provider": TOTALS_PROVIDER,
        "used_pct": min(100, percent(spend, budget)),
        "hits": totals["hits"],
        "misses": totals["requests"] - totals["hits"],
        # ponytail: assumes each cache hit would have cost an average paid answer; price each
        # hit's copied tokens with its model's rates if the exact saving matters.
        "saved": average_paid * totals["hits"],
    }


# Limits and cache. accounts.services.run_prompt() calls these before any model is used.


class LimitExceeded(Exception):
    """A request refused by check_rate_limit() or check_budget(). The views answer HTTP 429."""

    def __init__(self, kind, message, retry_after):
        super().__init__(message)
        self.kind = kind  # "rate" or "budget"
        self.message = message
        self.retry_after = retry_after  # seconds, sent as the Retry-After header


def limits_for(user):
    """The user's UsageLimit, created with the defaults if it doesn't exist yet."""
    return UsageLimit.objects.get_or_create(user=user)[0]


def check_rate_limit(user, limits):
    """Refuse the request if the user already sent requests_per_minute requests in the last minute."""
    now = timezone.now()
    recent = user.request_logs.filter(created_at__gt=now - RATE_WINDOW)
    # ponytail: count-then-save, so parallel requests can pass a few over the limit; an atomic
    # counter (e.g. Redis INCR) fixes that if it matters. Refused requests are not saved, so they don't count.
    if recent.count() < limits.requests_per_minute:
        return
    # A slot frees up once enough of these requests are older than one minute.
    times = list(recent.order_by("created_at").values_list("created_at", flat=True))
    frees_at = times[len(times) - limits.requests_per_minute] + RATE_WINDOW
    retry_after = max(1, math.ceil((frees_at - now).total_seconds()))
    allowed = limits.requests_per_minute
    logger.warning("User %s reached the rate limit of %d requests per minute", user.pk, allowed)
    raise LimitExceeded(
        "rate",
        f"Rate limit reached: {allowed} request{'' if allowed == 1 else 's'} per minute. Try again in "
        f"{retry_after} second{'' if retry_after == 1 else 's'}, or raise the limit under Usage → Quotas & cache settings.",
        retry_after,
    )


def check_budget(user, limits):
    """Refuse a new model call once this month's spending reaches the monthly budget."""
    spent = month_logs(user).aggregate(total=Sum("cost_usd"))["total"] or Decimal("0")
    budget = limits.monthly_budget_usd
    # ponytail: checked before each call, so the call that crosses the budget can end slightly over it.
    if spent < budget:
        return
    resets_at = (month_start() + timedelta(days=32)).replace(day=1)
    retry_after = max(1, math.ceil((resets_at - timezone.now()).total_seconds()))
    logger.warning("User %s reached their monthly budget", user.pk)
    raise LimitExceeded(
        "budget",
        f"Monthly budget reached: you spent {cost(spent, TOTALS_PROVIDER)} of {cost(budget, TOTALS_PROVIDER)}. "
        f"Raise the budget under Usage → Quotas & cache settings, or wait until {resets_at:%B} 1 (UTC).",
        retry_after,
    )


def find_cached_answer(user, prompt, priority, limits):
    """The user's newest successful answer to the same prompt and priority within the cache time, or None.

    Only the user's own answers are reused, errors never are, and answers saved before
    "Clear cache" are skipped.
    """
    if not limits.cache_enabled:
        return None
    since = timezone.now() - timedelta(minutes=limits.cache_ttl_minutes)
    if limits.cache_cleared_at and limits.cache_cleared_at > since:
        since = limits.cache_cleared_at
    return user.request_logs.filter(status="success", priority=priority, prompt=prompt, created_at__gt=since).first()
