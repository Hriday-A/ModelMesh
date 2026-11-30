# analytics: Manojkumar Mohankumar

- **Status:** P2-A4 work done on branch `feature/analytics-p2a4`, with a pull request to `main` for Hriday to merge. The full suite (101 tests) passes. The first version was merged through PR #1 on 2026-11-03.
- **Branch:** `feature/analytics-p2a4` (the P2-A3 branch was `feature/analytics`)
- **Wireframe screens:** 13 (Usage Dashboard), 14 (Quotas & Cache Settings)
- **Last updated:** 2026-11-30

## Built

- **Model** (`analytics/models.py`): `UsageLimit`, one per user (`user` one-to-one, `related_name="usage_limit"`). Fields:
  - `requests_per_minute`: 1–1000, default 60
  - `monthly_budget_usd`: at least 0.01, default 10.00. Despite the field name, the budget is in the provider's own unit (Lumen coins), like `RequestLog.cost_usd`.
  - `cache_enabled`: default on
  - `cache_ttl_minutes`: 15, 60 or 1440; default 60
  - `cache_cleared_at`: set by "Clear cache"
  - `updated_at`
  - Migrations: `0001_initial`, `0002_cache_cleared_at_budget_message`
- **Services** (`analytics/services.py`), all computed from the user's `accounts.RequestLog` rows:
  - `usage_summary(user, days)`: requests, total cost, average latency, cache hit rate, requests per day (every day in the range, including days with zero) and cost per model.
  - `month_summary(user, budget)`: this month's spending, percent of the budget used, cache hits and misses, and estimated savings.
  - Limits and cache, called by `accounts.services.run_prompt()` in this order:
    1. `check_rate_limit()`: counts the user's requests in the last 60 seconds.
    2. `find_cached_answer()`: the user's newest successful answer to the same prompt and priority within the cache time, skipping answers from before "Clear cache".
    3. `check_budget()`: this month's spending against the budget. Cached answers skip it, because they cost nothing.
  - Both checks raise `LimitExceeded` (kind, message, `retry_after`). The Playground and `/api/chat` turn it into HTTP 429.
  - Helpers: `limits_for(user)`, `month_logs(user)`, `logs_in_range(user, days)`, `range_start(days)`, and `RANGE_CHOICES` (7, 30 or 90 days).
- **Changes in `accounts`** (Hriday's app; no `RequestLog` fields changed):
  - `run_prompt()` applies the limits and the cache. A cache hit is saved as a new `RequestLog` with status `cached`, cost 0, and the reason "Cached answer from request #N". The router is not called, so no `RoutingDecision` is saved for it.
  - `PlaygroundView` shows the limit message with status 429.
  - `ChatAPIView` answers 429 with JSON (`error`, `limit`, `retry_after`) and a `Retry-After` header.
  - `HistoryFilterForm` has a "Model" filter that lists only models that answered this user.
- **Forms** (`analytics/forms.py`):
  - `RangeForm`: the range select. Invalid values fall back to 7 days.
  - `UsageLimitForm`: the budget is labeled in coins, with help text. Its error messages come from the model's validators.
- **Pages** (all require log-in):
  - `/usage/` (`analytics:dashboard`): range select, four tiles, requests-per-day bars, cost-by-model bars, a "Download CSV" link and a "Quotas & cache settings →" button. Costs use the shared `cost` filter. Each model name links to History, filtered by that model and the dashboard's date range.
  - `/usage/export.csv?days=7` (`analytics:export_csv`): the user's requests in the range. Prompts and answers are left out.
  - `/usage/limits/` (`analytics:limits`): the settings form; this month's spending with a progress bar; cache hits, misses and estimated savings; and the "Clear cache" button.
  - `/usage/limits/clear-cache/` (`analytics:clear_cache`): POST only.
- **Wiring:** `"analytics"` in `INSTALLED_APPS`, `("Usage", "analytics:dashboard")` in `MODELMESH_NAV`, `path("usage/", include("analytics.urls"))` in `modelmesh/urls.py`, styles at the end of `static/css/main.css`.
- **Admin:** `UsageLimit` is registered.
- **Fixes found while auditing this work** (small changes in other apps; each has a test):
  - `providers.services.recent_stats()` leaves out cache hits, which never reach the provider.
  - `router/llm.py` turns a connection that drops mid-answer into a provider error, so failover still happens.
  - `APIKey.authenticate()` refuses keys of deactivated users.
  - The "Success" and "Cached" badges meet 4.5:1 contrast.
  - Help texts are linked to their inputs (`aria-describedby`) in `templates/form_fields.html`.
- **Tests** (`analytics/tests.py`, 25 tests). The first 9 cover:
  - log-in is required
  - totals use only the user's own requests
  - the range filter works
  - a bad range falls back to 7 days
  - the CSV has only the user's own rows
  - the first visit creates default settings
  - valid settings are saved
  - bad values are rejected
  - the month summary counts cache hits

  The 16 added for P2-A4 cover:
  - 429 from the API and the Playground over the rate limit, with nothing saved and no model call
  - old requests don't count toward the rate limit
  - the budget refuses new model calls, but last month's spending doesn't count and cached answers still work
  - the cache serves the same prompt and priority, but not a different priority, an expired answer, an error, or when turned off
  - "Clear cache" works, needs POST and needs log-in
  - the History model filter
  - the dashboard's links to History
  - cache hits are left out of the Providers page stats
  - help texts are linked to their inputs

## Write-ups (P2-A4)

- **Differentiation (rubric 1.4):** [`docs/product_scope.md`](../product_scope.md#differentiation) compares ModelMesh with LiteLLM, OpenRouter and RouteLLM, with sources.
- **Security and reliability (rubric 5.5):** [`docs/security.md`](../security.md) has one section per rubric item, each with what we do, where in the code, and the remaining risk.

## Not built

- Load tests. They are not part of the P2-A4 split.

## P2-A4 checklist

- [x] Rate limit and monthly budget enforced on `/api/chat` and the Playground (HTTP 429)
- [x] Working response cache with "Clear cache"
- [x] Model filter in History, linked from the Usage dashboard
- [x] Differentiation section
- [x] Security write-up
- [x] Tests, README (API errors, features, document links)
- [ ] Pull request merged into `main` (Hriday)

## Depends on / used by

- **Depends on:** `accounts.RequestLog` (read only) and the shared `accounts` `cost` template filter.
- **Used by:** `accounts.services.run_prompt()` (limits and cache), `accounts.views` (`LimitExceeded` → 429), and the nav bar ("Usage" link).
