# ModelMesh: the AI component

INFO 490 Project 2, Team 7. This is the write-up of the AI feature in the `router` app. The longer plan
and design discussion is [docs/ai_plan.md](docs/ai_plan.md); the numbers below are copied from
[docs/eval/router_eval.md](docs/eval/router_eval.md) (good-answer bar 9) and
[docs/eval/router_eval_bar7.md](docs/eval/router_eval_bar7.md) (bar 7). General setup is in
[README.md](README.md).

## 1. What the AI does and why

ModelMesh sends each prompt to **one of three open-weight models served by UIUC Lumen**:

| Tier | Model (Lumen id) | Coins per 1M tokens (in / out) |
|---|---|---|
| Small | Ornith 1.0 35B (`ornith-1.0-35b`) | 0.05 / 0.10 |
| Medium | DeepSeek V4 Flash (`deepseek-v4-flash`) | 0.16 / 0.37 |
| Large | GLM 5.3 (`glm-5.3`) | 1.32 / 4.25 |

Prices are from [docs/ai_plan.md](docs/ai_plan.md), section 1. Sending everything to the large model wastes
coins; sending everything to the small one risks bad answers on hard prompts. The router **predicts each
model's chance of giving a good answer for this prompt**, then picks the best trade-off between that
chance, cost and speed for the user's priority (Balanced, Cheapest, Fastest or Best quality). The LLMs are
never trained or fine-tuned; only the router is.

## 2. Model and approach

The approach follows RouteLLM (Ong et al., 2024, arXiv 2406.18665), extended from two models to three.
Code: `router/classifier.py`, `router/scoring.py`, `router/services.py`.

1. **Embedding.** `sentence-transformers/all-MiniLM-L6-v2` (CPU, 384 numbers per prompt). The classifier
   reads only the first 2,000 characters (`ROUTER_CLASSIFIER_MAX_CHARS`); the LLM gets the full prompt.
2. **Predictors.** One scikit-learn logistic regression per model gives P(good answer). A second one
   predicts the category (coding, math, summarization, writing, extraction, chat). If a model's training
   labels are all one class, a smoothed constant probability `(positives + 1) / (n + 2)` is stored instead
   (`router/training.py`).
3. **Feedback blend.** For each model, P(good) is pulled toward users' star ratings for answers in the
   same predicted category: `(5·P + n·stars/5) / (5 + n)` (`scoring.blend_feedback`). Without ratings, P is unchanged.
4. **Score.** `score = P(good) × w_quality − price × w_cost − slowness × w_speed`. Price and slowness are
   each model's median measured cost and latency over its last 50 successful answers (the benchmark
   values until it has 5), relative to the most expensive and slowest candidate (0 to 1). If a measured
   cost is missing for any model, list prices on a typical request (500 in, 1,000 out tokens) are used;
   if a latency is missing, speed is ignored. Base weights by priority (`scoring.PRIORITY_WEIGHTS`),
   multiplied by the staff sliders on the Routing page:

   | Priority | Quality | Cost | Speed |
   |---|---|---|---|
   | Balanced | 1.0 | 0.3 | 0.2 |
   | Cheapest | 1.0 | 0.8 | 0.1 |
   | Fastest | 1.0 | 0.1 | 0.8 |
   | Best quality | 1.0 | 0.0 | 0.0 |

5. **Confidence bar.** If the top model's P(good) is below the threshold (default 0.6, staff can set
   0.3 to 0.95), models that clear it move to the front. If none clears it, models are ordered by P(good).
6. **Staff keyword rules.** The first enabled rule whose keyword matches (whole words) puts its preferred
   model, then its optional fallback model, at the front and sets the category.
7. **Failover.** `route()` calls the models in order; if one raises a provider error (timeout, rate limit,
   empty answer, thinking budget used up), the next is tried. Every attempt is stored in `RoutingDecision`.
   If all fail, the request is saved as an error.
8. **No artifact or classifier error.** If `router/artifacts/router.joblib` is missing, unreadable, or does
   not know every enabled model, **keyword rules** (`router/features.py`) pick a tier from the prompt's
   category and complexity (large for "Best quality", one tier lower for Cheapest and Fastest) and the
   decision is recorded as `keyword_fallback`.
9. **Output.** The chosen model, an ordered fallback list, the category, P(good) and score for every model,
   and a one-line reason shown in the Playground and on the explanation page.

Median overhead before the LLM call: 9 ms (CPU, embedder loaded) in the evaluation report.

## 3. Training data and labeling

Files are in `router/benchmark/` ([README](router/benchmark/README.md)).

- **Prompts:** 200 items from public benchmarks (MBPP, HumanEval, BigCodeBench-Hard, GSM8K, MATH-500, XSum,
  CNN/DailyMail, SQuAD v2, Dolly, DROP, MT-Bench, IFEval, Arena-Hard) across six categories and easy,
  medium and hard difficulty. Sources and licenses: [router/benchmark/SOURCES.md](router/benchmark/SOURCES.md).
- **Answers:** every prompt was run through all three models (`run_benchmark`, results in `results.jsonl`),
  recording tokens, latency and cost.
- **Judge:** GPT-6 Astra (High) in ChatGPT, 20 batches on 2026-11-07
  ([judgments/JUDGE.md](router/benchmark/judgments/JUDGE.md)). Answers were shown as A/B/C in random order without
  model names; the judge scored quality only, 1 to 10, with the rubric in [router/benchmark/rubric.md](router/benchmark/rubric.md).
  Reference answers were shown to the judge, never to the models.
- **No-answers:** a timeout or a spent thinking budget is scored 1 automatically and not sent to the judge.
- **Label:** a score of 9 or more counts as a good answer (`ROUTER_GOOD_SCORE`, default 9). The bar was first 7,
  but then 75 to 89% of training answers were "good" and the classifiers learned nothing beyond the base rate
  (`router/training.py`, `docs/ai_plan.md` section 6). 196 of the 200 prompts have a label for all three models.
- **Split:** `split.json`, seed 42, stratified by category: 156 train, 40 held-out test.

## 4. Evaluation results

Held-out set: **40 prompts** the router never saw, one prompt moves a rate by 2.5 points, so differences of
a few points are noise. Source: [docs/eval/router_eval.md](docs/eval/router_eval.md) (generated 2026-11-07). "Good" = judge score 9+.
Cost is in Lumen coins for all 40 prompts; "quality kept" and cost % are relative to always using GLM 5.3.

| Strategy | Avg score | Good answers | Total cost (coins) | Avg latency | Cost vs. always-GLM 5.3 |
|---|---|---|---|---|---|
| Always Ornith 1.0 35B | 8.30 | 57% | 0.0083 | 13.3 s | 12% |
| Always DeepSeek V4 Flash | 8.25 | 75% | 0.0075 | 58.4 s | 11% |
| Always GLM 5.3 | 9.28 | 80% | 0.0717 | 3.2 s | 100% |
| Random (expected) | 8.61 | 71% | 0.0292 | 25.0 s | 41% |
| Keyword rules (no ML) | 8.38 | 70% | 0.0239 | 35.6 s | 33% |
| **Router, Balanced** | 8.75 | 78% | 0.0332 | 31.2 s | 46% |
| Router, Cheapest | 8.75 | 78% | 0.0332 | 31.3 s | 46% |
| Router, Fastest | 9.25 | 78% | 0.0698 | 3.4 s | 97% |
| Router, Best quality | 9.15 | 80% | 0.0554 | 13.9 s | 77% |
| Oracle (cheapest good model per prompt) | 9.35 | 90% | 0.0398 | 16.1 s | 56% |

Reading it honestly:

- Balanced keeps 94% of always-GLM's average score (8.75 vs 9.28) at 46% of its cost, and beats random and the
  keyword baseline on score and good-answer rate (78% vs 71% and 70%). It is not better than always-GLM on quality.
- Always-DeepSeek and always-Ornith are cheaper still, but with a lower good-answer rate. DeepSeek is slow on Lumen (58.4 s average,
  partly timeouts scored as failures).
- Cheapest and Balanced give identical picks on this set (the confidence bar overrides the cost weight, see the cost-weight
  table in the report). Fastest is effectively always-GLM.
- Prediction quality is modest. Brier scores (lower is better): Ornith 0.223, DeepSeek 0.186, GLM 0.174. Category accuracy: 90%.
- At the older bar of 7 ([router_eval_bar7.md](docs/eval/router_eval_bar7.md)), Balanced reached 90% good answers at 45% of
  always-GLM's cost, but the classifiers mostly reflected base rates there, which is why the bar was raised.
- No fresh hand-written test set was run, so benchmark contamination (models having seen public items) is unmeasured.

## 5. How to reproduce

Run from the project root with the virtualenv active; `LUMEN_API_KEY` is needed only for `run_benchmark`.
Commands live in `router/management/commands/`.

```bash
python manage.py run_benchmark --limit 3        # try 3 prompts; then run without --limit
#   options: --models, --max-spend (default 10 coins), --retry-errors, --skip P015, --workers N, --retries N, --in-file-order
python manage.py export_for_judging --batch-size 10   # writes judge_batches/ (--seed for label shuffling)
python manage.py judge_clipboard                      # optional helper: copy each batch, paste the reply
python manage.py import_judgments                     # validates judgments, writes labels.csv
python manage.py train_router                         # --test-size 0.2 --seed 42 --resplit; writes router/artifacts/router.joblib
python manage.py evaluate_router                      # --output PATH (default docs/eval/router_eval.md); no API calls
ROUTER_GOOD_SCORE=7 python manage.py train_router     # the bar-7 comparison
```

`train_router` reuses `split.json` unless you pass `--resplit`, so the test set stays fixed. The app reloads the artifact when
the file changes.

## 6. Runtime and configuration

| Variable | Default | Effect |
|---|---|---|
| `LUMEN_API_KEY` | none | Key for Lumen; without it every call fails with "No Lumen API key found" |
| `LUMEN_BASE_URL` | `https://lumen.computes.illinois.edu/v1` | Lumen API address |
| `ROUTER_REASONING_EFFORT` | `high` | Thinking effort sent to every model |
| `ROUTER_MAX_TOKENS` | `12000` | Cap per answer, including thinking |
| `ROUTER_TIMEOUT_SECONDS` | `120` | Wait per model before failover |
| `ROUTER_ARTIFACT_PATH` | `router/artifacts/router.joblib` | Trained router |
| `ROUTER_EMBEDDER` | `sentence-transformers/all-MiniLM-L6-v2` | Embedding model |
| `ROUTER_GOOD_SCORE` | `9` | Judge score that counts as good (training and evaluation) |
| `MODELMESH_ROUTER` | `router.services.route` | Router function (`accounts.services.default_router` gives offline mock answers) |

The embedder is about 90 MB, downloaded once. The first request after a start is slower while it loads (the production
server warms it up, see [docs/deployment.md](docs/deployment.md)); the server uses about 400 MB of memory.

## 7. Limitations and failure modes

- **Small data.** 156 training prompts and 40 test prompts. Results are noisy, and the medium and large classifiers
  beat their base rates by little ([docs/ai_plan.md](docs/ai_plan.md), section 6).
- **Judge bias.** One LLM judge (GPT-6 Astra) is the only quality signal; no human agreement check was done. Labels skew
  high (about half of judged answers got 10).
- **Contamination and domain shift.** Benchmark items are public and may be memorized by the models; the router may
  over-trust the small model on new hard prompts. Everyday chat prompts are underrepresented.
- **Timeouts counted as failures.** Part of DeepSeek's "failure" is Lumen serving speed, and some timeouts got less time than planned.
- **Single turn only.** No conversation history is used for routing.
- **Costs are in Lumen coins.** The database field is still named `cost_usd`, and the CSV export uses that column name,
  but the app pages show coins (`accounts/templatetags/costs.py`). Coins are a UIUC allowance, not dollars.
- **Shared student key.** All users share the server's one Lumen key, so per-user budgets do not cap total spend, and a
  student coin pool lasts only about 1,000 users ([docs/cost_scaling.md](docs/cost_scaling.md)). Per-user Lumen keys are planned, not built.
- **Two model tables.** `providers.AIModel` and `router.RouterModel` are not unified; model IDs must match by hand.
- **Failover is between models, not providers**, since all three are on Lumen. Failover between models is covered by 18 automated tests (`FailoverTests` and `FailoverLumenTests` in `router/tests.py`), with the network calls mocked.
- **Savings are estimates.** "Saved" assumes the priciest model would use the same token count, which thinking models do not.
- **Cold start.** First request after a restart (or a Render free-plan wake-up) is slow.
- **Staleness.** The cache can return an old answer for time-sensitive questions (user-set expiry, "Clear cache").

## 8. Responsible AI and safety

- **Where prompts go.** Only to UIUC Lumen for answers. The embedding model runs on ModelMesh's own server. The offline judge saw
  benchmark prompts the team chose, never user prompts.
- **Secrets.** `LUMEN_API_KEY` and `DJANGO_SECRET_KEY` come from the environment (`.env` is not committed). ModelMesh API keys
  (`mm_...`) are stored only as SHA-256 hashes.
- **What is stored.** Each request is saved as an `accounts.RequestLog` row: user, key, source, priority, prompt, response,
  provider, model, routing reason, status, error, tokens, cost, latency, time. A `RoutingDecision` stores the category,
  per-model scores and each attempt. Star ratings are stored as `Feedback`. Only the owner can see their rows in the app;
  staff can read them in the Django admin. Users cannot yet delete their history.
- **Logs.** Server logs record a request ID, source, model and timing, never the prompt or answer. The CSV export omits both.
- **Transparency.** Every answer shows why a model was chosen, and the explanation page shows all models' scores.
- **Limits.** Per-user rate limit (default 60 a minute) and monthly budget (default 10 coins) return HTTP 429; answers are
  capped at 12,000 tokens and 120 s.
- **Not covered.** ModelMesh does not moderate prompts or answers, and prompt injection can only affect that one answer (models
  have no tools or data access). See [docs/security.md](docs/security.md).
