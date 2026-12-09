# accounts: Hriday Agarwal

- **Status:** all four apps merged into `main` and tested together. README updated for the finished first draft.
- **Branch:** `main` (merges everyone's pull requests)
- **Wireframe screens:** 1–8 (Home, Sign up, Log in, Playground, History, Request detail, API Keys, Profile)
- **Last updated:** 2026-12-08

## Built so far

- **Models** (`accounts/models.py`):
  - `UserProfile`: one per user, created on sign-up by `accounts/signals.py`. Holds the organization and default priority.
  - `APIKey`: keys start with `mm_`. Only a SHA-256 hash is stored. The full key is shown once, keys can be revoked, and each user can have at most 5 active.
  - `RequestLog`: one row per prompt. Fields: user, key, source, priority, prompt, response, provider, model used, routing reason, status (`success`, `cached` or `error`), error message, input and output tokens, cost, latency, created time.
- **Services** (`accounts/services.py`): `run_prompt()`, `ProviderError`, `estimate_cost()` (one global price from environment variables), `mock_completion()`, `anthropic_completion()`, and the placeholder `default_router()`.
- **Pages:** `/` home, `/signup/`, `/login/`, `/logout/`, `/profile/`, `/keys/` and `/keys/<id>/revoke/`, `/playground/`, `/history/` (search, status, source and date filters, 20 rows per page), `/history/<id>/`.
- **JSON API:** `POST /api/chat` with `Authorization: Bearer mm_...`. Returns 401 for a bad key, 400 for a bad body, 502 when the provider fails.
- **Shared UI:** `templates/base.html` (its nav is built from `MODELMESH_NAV`), `templates/form_fields.html`, `static/css/main.css`.
- **Tests:** 23 in `accounts/tests.py`. These include the real-provider path with the SDK mocked, so they use no API key. Provider failures, including a missing key, show an error instead of crashing.

## P2-A3 tasks (due 2026-11-09)

- [x] `analytics`: in `INSTALLED_APPS`, `MODELMESH_NAV` and `modelmesh/urls.py`; merged (PR #1).
- [x] `providers` (PR #3) and `router` (PR #2): merged; conflicts in settings, URLs and CSS resolved by keeping both apps.
- [x] After each merge, run `python manage.py test` and try the Playground. On 2026-11-09 all 80 tests pass; one providers test was pinned to the mock route, since the router is now the default.
- [x] Full flow tested on 2026-11-09 without a Lumen key: the prompt goes through the trained classifier, is saved with its routing decision and a clear "No Lumen API key" error, and the Playground links to the explanation page. A live Lumen answer was checked on the router branch.

## Submission piece: GitHub and README (Requirement 5, 10 pts)

- [x] Update `README.md`: setup, environment variables, `migrate` for all apps, how to run the prototype and how to try the AI feature.
- [x] README updated for all four apps: Lumen key setup, environment variables, how the router works, and links to every document. `requirements.txt` includes the router's packages.
- [x] Link `docs/product_scope.md` from the README.
- [x] Link `docs/ai_plan.md` and `docs/roadmap.md` from the README.
- [x] Check that no `.env` file or key is committed (scanned all history on 2026-11-05). `*.bin`, `*.safetensors` and `*.pt` are in `.gitignore`. Scan again before submitting.
- [ ] 2026-11-08: clone the repo fresh and follow the README from scratch.
- [x] 2026-11-09: submit the repository URL on Canvas. The repo is public.

## Used by

Every app reads `RequestLog` and extends `base.html`.

## P2-A4 tasks (due 2026-12-08)

- [x] Production settings: secret key required when debug is off, allowed hosts and CSRF origins from the environment, HTTPS-only cookies and redirect, HSTS, WhiteNoise for static files, `DATABASE_URL` support, console logging without prompt text.
- [x] Server setup: `gunicorn.conf.py` (one worker, 4 threads, 400 s timeout, embedding-model warm-up), `Procfile`, `build.sh`, `.python-version`, CPU-only PyTorch for Linux.
- [x] Checked that Lumen is reachable off campus, so a public host works.
- [x] Measured memory: about 400 MB per worker with the classifier loaded, so a 1 GB plan.
- [x] Tested production mode locally with gunicorn (see `docs/deployment.md`).
- [x] Shared `{{ log|cost }}` template filter (`accounts/templatetags/costs.py`): Lumen in coins, mock as free, others in dollars. Used on the Playground, History and request detail. Manoj (Usage page) and Srinath (router pages) can load it with `{% load costs %}`.
- [x] `docs/deployment.md` and the README's deploy section.
- [x] Create the host account and deploy; add the live URL to the README and `docs/deployment.md`. Live at https://modelmesh-1cul.onrender.com (Render free plan).
- [x] Live Lumen test on the deployed site: a real answer from DeepSeek V4 Flash in 3.0 s (`docs/deployment.md`).
- [x] Merge the team's P2-A4 pull requests as they arrive (PRs #5 and #6 merged). The host runs `migrate` on every deploy.
- [ ] Final secret scan, fresh-clone test and push by 2026-12-07.
- [ ] Submit the final repository URL on Canvas by 2026-12-08 23:59.
