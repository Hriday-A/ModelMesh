# providers: Omkar Chougule

- **Status:** merged into `main` (PR #3)
- **Branch:** `feature/providers`
- **Wireframe screens:** 9 (Providers & Health), 10 (Add / Edit Provider)
- **Last updated:** 2026-12-08

## P2-A3 tasks (due 2026-11-09)

- [x] `providers` app
- [x] Models:
  - `Provider`: name, short ID (`slug`, matches `RequestLog.provider`), API base URL, enabled, health status, health detail, last checked time.
  - `AIModel`: linked to a `Provider`, with `model_id`, `input_price_per_m`, `output_price_per_m`, `weight` (0–100) and `enabled`. The field names match `router.RouterModel` so the two tables can be merged later.
- [x] Migrations, and admin pages for both models. Migration `0002` adds the Mock provider and UIUC Lumen with the router's three models and prices.
- [x] Providers list page (Screen 9) at `/providers/`. It shows each provider's health, models and prices, and its answered requests and average latency over the last 24 hours. Staff users get "Check now" and "Edit".
- [x] Add / Edit provider form (Screen 10) at `/providers/new/` and `/providers/<id>/edit/`. One page edits the provider and its models. Only staff users can use it. It checks that required fields are filled, costs aren't negative, and the weight is from 0 to 100.
- [x] Moved `anthropic_completion()` into `providers/services.py`. `accounts.services.estimate_cost()` now uses the model's own prices from `AIModel`. Models that aren't registered fall back to the `MODELMESH_*_PRICE` settings.
- [x] Added the app to `INSTALLED_APPS`, a "Providers" link to `MODELMESH_NAV`, and its URLs to `modelmesh/urls.py`.
- [x] 19 tests in `providers/tests.py`.
- [x] Open the pull request to `main`. Merged as PR #3.

## P2-A4 tasks (due 2026-12-08)

In order of priority. Nothing here waits on a reply from NCSA.

### 1. Merge `AIModel` and `RouterModel` into one table (with Srinath) — overdue since 2026-11-22

- [ ] Agree with Srinath: `RouterModel` becomes `AIModel`, or links to it.
- [ ] Write the migration that keeps the router's three Lumen models, prices, measured latency and cost.
- [ ] Update `providers/tests.py` and `router/tests.py`.
- [ ] Open the pull request after PR #5 merges, because PR #5 also edits `providers/services.py`.
- Blocks Hriday, who runs `migrate` on the host after this merge (`hriday-accounts.md`).

### 2. Cost comparison and 10,000-user scaling plan — `docs/cost_scaling.md`, PR #6 (merged)

- [x] Draft: cost per prompt for each routing strategy, workload for 10,000 users, today's capacity, bottlenecks, hosting prices, monthly totals and a staged plan.
- [x] Lumen coin pool: plans on the student pool (10 coins, +0.10 an hour), since Lumen only serves UIUC accounts. A larger pool and per-key rate limits are written as assumptions.
- [ ] Host and Postgres plan prices, agreed with Hriday.
- [ ] Optional: dollar prices for comparable commercial models, for a public version.
- [ ] After deployment: the real cache hit rate and a short load test.
- [ ] Optional: email help@ncsa.illinois.edu (subject "Lumen") about a larger project pool and rate limits. A reply only updates the assumptions.

### 3. Lumen items to raise with Srinath and Hriday

- [x] **Address change (done: the default is now `lumen.computes.illinois.edu`):** Lumen is now at `lumen.computes.illinois.edu`, but `LUMEN_BASE_URL` still defaults to `lumen.ncsa.illinois.edu` (`modelmesh/settings.py`, `docs/deployment.md`). Test the old address before deployment.
- [ ] **Shared key or per-user keys:** one shared student key runs out of coins near 1,000 users. `docs/cost_scaling.md` recommends per-user Lumen keys on campus. Decide whether to build it before 2026-12-08 (stored encrypted, a profile field, a change in `router/llm.py`) or describe it as the plan.

### 4. Bring `docs/roadmap.md` up to date — around 2026-12-06 to 12-07

- [x] After PRs #5 and #6 merged: roadmap brought up to date on 2026-12-08. Rows that were out of date:
  - Deployment says "Not started / To be assigned", but Hriday has set it up.
  - Limits and caching are done in PR #5.
  - The test count (80) has gone up.
  - The `AIModel`/`RouterModel` date (2026-11-22) has passed.
  - Cost and scaling is now in progress (PR #6).

### Shared with the team

- [x] Three-minute demo video (all members), done by 2026-12-08.
- [x] Failover tests: 18 tests in `router/tests.py` (2026-12-08). All three models are on Lumen, so these cover failover between models. Could also fix the providers page's missing error rate: failed requests are saved without a provider (see "How health works").
- [x] `README_AI.md` written (repo root), 2026-12-08.

## How health works

"Check now" sends a GET to the provider's base URL. Any answer below HTTP 500 (including 401 when no key is sent) counts as healthy. A 5xx answer counts as degraded. No answer counts as down. The mock provider has no URL and is always healthy. Failed requests are saved without a provider, so the error rate can't be computed from `RequestLog` yet.

## Submission piece: roadmap table (Requirement 4, 15 pts)

- [x] `docs/roadmap.md` with Task, Current Status, Responsible Member and Expected Completion for all six rows.
- [x] After the `providers` and `router` PRs merged, change "On branch" to "Merged" (done 2026-11-09).

## Notes for teammates

- **Srinath:** `router.RouterModel` and `providers.AIModel` overlap. For the draft they stay separate. After 2026-11-09, `RouterModel` could become `AIModel` or link to it. The router's signal still overwrites `RequestLog.cost_usd` with its own price, so the two don't conflict.
- **Merge conflicts:** `feature/router` also edits `INSTALLED_APPS`, `MODELMESH_NAV`, `modelmesh/urls.py` and the end of `static/css/main.css`. Whichever PR merges second needs to keep both sets of lines.

## Depends on / used by

- **Depends on:** `accounts.RequestLog` and `accounts.services.ProviderError`.
- **Used by:** `accounts.services.estimate_cost()` and `default_router()`. Later, the `router` app.
