# Security and reliability

Part 5.5 of the final submission. The main risks for an AI gateway like ModelMesh are leaked keys, runaway spending, abuse of the API, exposure of users' prompts, and wrong or unsafe answers. Each section below says what ModelMesh does, where in the code, and what risk remains.

Deployment settings (HTTPS, allowed hosts, production error pages) are described in [deployment.md](deployment.md).

## 1. Environment variables

- Secrets come only from environment variables: `DJANGO_SECRET_KEY`, `LUMEN_API_KEY` and `DATABASE_URL` (`modelmesh/settings.py`).
- For local work, a `.env` file is read at start-up; real environment variables win over it. `.env` is in `.gitignore`, and `.env.example` lists the variable names without values.
- With `DJANGO_DEBUG=false`, the app refuses to start without `DJANGO_SECRET_KEY`, so the public development key can't reach production. An automated test checks this (`accounts/tests.py`, `ProductionSettingsTests`).
- **Remaining risk:** a leaked key stays valid until someone rotates it. A secret scan of the Git history is on the final integration checklist.

## 2. Input validation

- The Playground and `POST /api/chat` share one form (`accounts/forms.py`, `PlaygroundForm`). A prompt is required, is trimmed, and is at most 8,000 characters. The priority must be one of the four choices.
- `/api/chat` answers 400 when the body isn't a JSON object, and lists the field errors (`accounts/views.py`).
- The other forms check their values too:
  - Quotas & cache settings: 1–1,000 requests per minute and a budget of at least 0.01.
  - History filters: choice and date fields.
  - New API keys: at most 5 active keys per user.
  - The routing preview API: prompts of at most 20,000 characters.
- The router's classifier reads only the first 2,000 characters of a prompt (`ROUTER_CLASSIFIER_MAX_CHARS`). Each answer is capped at 12,000 tokens (`ROUTER_MAX_TOKENS`).
- All database access goes through Django's ORM, which passes values as query parameters. The code has no raw SQL.

## 3. Authentication and permissions

- People log in with Django accounts that use Django's password validators. Every page except home, sign-up, log-in and Django's password-reset pages requires a login (`LoginRequiredMixin`). The two JSON APIs take an API key instead; the routing preview API also accepts a logged-in session.
- The password-reset form answers the same way whether or not an email address has an account, so it doesn't reveal who is signed up.
- Users can only reach their own data. History, request details, the explanation page, API keys, usage and the CSV export are all queried through the logged-in user. Another user's request ID returns 404.
- Only staff can change routing rules, routing weights and providers, or run provider health checks. Other users get 403 (`StaffRequiredMixin` in `router/views.py` and `providers/views.py`).
- Programs authenticate with API keys (`Authorization: Bearer mm_...`) instead of passwords.
- All web forms use Django's CSRF protection. Two JSON endpoints are exempt:
  - `/api/chat` authenticates only with a key, not a cookie.
  - The routing preview API also accepts a session cookie, but it only returns a routing decision and changes nothing.
- **Remaining risks:**
  - There is no limit on login attempts and no two-factor login. Next step: lock an account for a few minutes after repeated failed logins.
  - No email service is configured, so password-reset emails are not sent. Until one is, staff reset passwords in the Django admin.

## 4. API key protection

- ModelMesh keys are random (`secrets.token_urlsafe(32)` after the `mm_` prefix). Only a SHA-256 hash is stored, so a copied database contains no usable keys (`accounts/models.py`, `APIKey`).
- The full key is shown once, right after it is created. After that, users see only its first 10 characters.
- Users can revoke a key at any time. Each key records when it was last used. When staff deactivate a user, that user's keys stop working too.
- The Lumen key never leaves the server. It is read from the environment and sent only in the server's own request to Lumen (`router/llm.py`). It is never stored in the database, shown on a page or written to a log. Provider records hold prices and health, not keys.
- **Remaining risk:** ModelMesh keys don't expire. Next step: optional expiry dates.

## 5. Error handling

- A model failure never crashes a request. Error replies, timeouts and connections that drop mid-answer all become a provider error (`router/llm.py`). The router then tries the next model in its ranked order. If every model fails, the request is saved with status "error" and the reason (`accounts/services.py`, `router/services.py`).
- The API uses clear status codes:
  - 400: invalid input
  - 401: missing or revoked key
  - 405: wrong method
  - 429: a limit was reached
  - 502: every model failed
- Each Lumen call times out after 120 seconds (`ROUTER_TIMEOUT_SECONDS`). A missing Lumen key gives the message "No Lumen API key found" instead of a crash.
- With debug off, errors show a plain page with no code or settings.

## 6. Rate limiting

Added in P2-A4 (`analytics/services.py`, applied in `accounts.services.run_prompt()`):

- **Requests per minute.** Each user has a limit, 60 by default, which the user can set from 1 to 1,000. ModelMesh counts the user's requests in the last 60 seconds. Over the limit, the API answers **429** with a `Retry-After` header giving the seconds until a slot frees up. The Playground shows the same message.
- **Monthly budget.** Each user has a budget in Lumen coins, 10 by default. Once this month's spending reaches it, prompts that need a model get 429. They work again on the first day of next month (months follow UTC, the server's time zone), or as soon as the user raises the budget.
- **Cache.** A repeated prompt with the same priority, within the user's cache time, gets the stored answer without calling a model. A cached answer costs nothing, so it still works over the budget. The rate limit applies to every request.
- The checks run in `run_prompt()`, the one function every prompt passes through, so neither the Playground nor the API can skip them.
- Refused requests are not saved as usage. Each refusal writes a warning to the log, without the prompt.
- **Remaining risks:**
  - The count is read before the request is saved, so a burst of parallel requests can pass a few over the limit.
  - A request is counted only when it finishes, so one user can start several slow requests at once. With 4 server threads, that can make other users wait.
  - The request that crosses the budget can finish slightly over it.
  - A model call that fails after using tokens (for example an answer cut off at the token cap) is saved with no cost, so it doesn't count toward the budget.
  - Users set their own limits, so these protect a user's own spending rather than the server. No administrator maximum exists yet.
  - Anyone can sign up, and every user's prompts use the server's one Lumen key, so per-user budgets don't cap the total spend.
  - The routing preview API calls no model, so it is not limited.
- **Next steps:**
  - an administrator maximum per user and a total spending cap for the server
  - counting the cost of failed calls
  - an atomic counter (for example Redis) if ModelMesh runs on several servers

## 7. Logging and monitoring

- Logs go to the console, which the host collects (`LOGGING` in `modelmesh/settings.py`). Each request writes one line with its ID, its source, the model that answered (or the error, or that the cache served it) and its time. The prompt and the answer are never logged. Failures and refusals are logged as warnings.
- The Usage dashboard shows each user's requests, cost, average latency, cache hit rate, requests per day and cost per model. The CSV export leaves out prompts and answers.
- Every routing decision is saved with each model's score and every failover attempt (`RoutingDecision`). The explanation page shows them.
- **Remaining risk:** nothing alerts the team when errors spike. Next step: an error-tracking service connected to the logs.

## 8. User privacy

- Prompts and answers are stored so users can see their history. In the app, only the owner can open them. Staff with access to the Django admin can also read them there.
- Prompts and answers are never written to the logs. The CSV export leaves them out.
- The cache reuses only the user's own answers. "Clear cache" stops ModelMesh from reusing anything saved before that moment.
- With the default router, prompts go to UIUC Lumen for answers and to no other outside service. The router's embedding model runs on ModelMesh's own server.
- **Remaining risk:** users can't delete their history or their account themselves, and old requests are kept indefinitely. Next steps: a "delete my data" option and a retention period.

## 9. AI-related risks

- **Wrong model choice.** If the router's top pick is unlikely to answer well (under the 0.6 confidence bar), models that clear the bar move to the front. Without a trained classifier, keyword rules decide. Staff rules can override the router, and failover tries the next model when one fails.
- **Wrong or weak answers.** Answer quality is measured, not assumed. On 40 held-out prompts, 78% of Balanced answers were near-perfect (judge score 9 or 10) ([evaluation](eval/router_eval.md)). Users can see why a model was chosen and rate the answer, and ratings change later choices.
- **Unsafe output in the page.** Answers are shown as escaped text (Django autoescaping, with no `|safe` on model output). A model that returns HTML or a script can't run it in the user's browser.
- **Prompt injection.** The router only classifies prompts; it doesn't follow instructions in them. ModelMesh gives the models no tools and no access to its data, so an injected instruction can only change that one answer.
- **Runaway cost.** Budgets, rate limits, the 12,000-token cap on each answer and the 120-second timeout limit what one user or one prompt can cost. Section 6 lists the gaps.
- **Out-of-date cached answers.** A cached answer can be stale for a time-sensitive question. Answers are kept for at most a day (the user picks 15 minutes, 1 hour or 1 day), and "Clear cache" or turning the cache off avoids it.
- **Bias in the training labels.** A single LLM judge scored the answers the router learned from. [ai_plan.md](ai_plan.md) records this limitation.
- **Remaining risk:** ModelMesh doesn't filter harmful content itself. Next step: a moderation check on prompts and answers.
