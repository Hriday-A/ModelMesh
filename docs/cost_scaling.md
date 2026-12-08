# Cost comparison and scaling plan

What ModelMesh costs to run, how routing changes that cost, and what has to change to serve
10,000 users. Parts 5–6 of the final submission. Deployment itself is in
[deployment.md](deployment.md) and security in [security.md](security.md).

**Status: draft (Omkar, started 2026-11-30).** Items marked **TODO** need a number we don't have
yet.

## 1. Where the money goes

ModelMesh has two kinds of cost:

| Cost | What drives it | Unit |
|---|---|---|
| **Model calls** | Every answered prompt. Each one is priced with its model's input and output prices (`providers.AIModel`, `router.RouterModel`) | Lumen coins |
| **Hosting** | One web service (Django, gunicorn and the router's embedding model) and a Postgres database | US dollars per month |

The large language models run on UIUC Lumen, not on our server. The server runs Django and a small
embedding model (`all-MiniLM-L6-v2`, about 9 ms of CPU time per prompt), so it needs memory more
than CPU, and no GPU.

### Lumen is a university service, not a public one

Lumen is open only to University of Illinois accounts. Coins are an internal allowance, not
something anyone can buy: each account's group sets a coin pool with a maximum and an hourly refill.
We found no dollar price per coin.

| Group | Pool | Refill | Most a month | Source |
|---|---|---|---|---|
| UIUC student (`uiuc-student`) | 10 coins | +0.10 coins an hour | about 72 coins (+10 at the start) | A team member's Lumen profile, 2026-11-30 |

**Assumptions,** since NCSA hasn't confirmed pool sizes or rate limits:

- **No larger pool.** This plan uses the student pool above, the worst case. A larger project pool
  from NCSA would only make it easier.
- **Students are the users who matter.** ModelMesh is aimed at students, so faculty and staff pools,
  which may differ, are left out.
- **Rate limits per key are unknown.** We treat them as a risk (section 4) and plan around them with
  per-user keys and a second provider, so no single key carries all the traffic.

This changes what the coin figures below mean:

- **For UIUC users,** coins are the real limit. The question is whether the pool lasts, not what it
  costs in dollars.
- **For anyone outside UIUC,** Lumen is not available at all. A public version of ModelMesh would
  need commercial providers billed in dollars. The coin figures then only compare the routing
  strategies with each other. **TODO:** find dollar prices for comparable commercial models and add
  a USD column.

Lumen has also moved to `lumen.computes.illinois.edu`. Both addresses answered the same way on
2026-12-01, and `LUMEN_BASE_URL` now defaults to the new one.

## 2. Model cost per prompt, by routing strategy

These figures come from the 40 held-out prompts in [eval/router_eval.md](eval/router_eval.md):
total coins divided by 40, so they are averages, not medians. All three models are thinking
models, so one long answer can cost much more than the average (see [ai_plan.md](ai_plan.md),
section 7).

| Strategy | Coins per prompt | Coins per 1,000 prompts | Near-perfect answers | Avg latency |
|---|---|---|---|---|
| Always Ornith 1.0 35B (small) | 0.000208 | 0.21 | 57% | 13.3 s |
| Always DeepSeek V4 Flash (medium) | 0.000188 | 0.19 | 75% | 58.4 s |
| Always GLM 5.3 (large) | 0.001793 | 1.79 | 80% | 3.2 s |
| Keyword rules (no ML) | 0.000598 | 0.60 | 70% | 35.6 s |
| **Router · Balanced (default)** | **0.000830** | **0.83** | **78%** | 31.2 s |
| Router · Best quality | 0.001385 | 1.39 | 80% | 13.9 s |
| Oracle (perfect router) | 0.000995 | 1.00 | 90% | 16.1 s |

What this shows:

- **Balanced costs 46% of always using GLM** and keeps 78% near-perfect answers against GLM's 80%.
  This is the main saving ModelMesh offers over a team that sends everything to the best model.
- **Always DeepSeek is the cheapest acceptable option** (75% at 11% of GLM's cost), but its answers
  take about a minute on Lumen. That is too slow for the Playground, and a held thread costs server
  capacity (section 4).
- **Speed and cost pull apart.** GLM is the fastest and the most expensive. So the Fastest
  priority costs nearly as much as always using GLM (97%).

### Cache savings

The response cache on `feature/analytics-p2a4` answers a repeated prompt from the same user, with the
same priority, without calling a model. A cache hit costs no coins and takes milliseconds. We have
no measured hit rate yet. The tables below assume **20%** as an example. **TODO:** replace it with
the hit rate from the Usage page after the deployed app has real traffic.

## 3. Workload assumptions for 10,000 users

| Assumption | Value | Why |
|---|---|---|
| Registered users | 10,000 | Target in the assignment |
| Active on a given day | 30% (3,000) | Students and small teams use it around assignments, not every day |
| Prompts per active user per day | 10 | A working session in the Playground or a small app on the API |
| Prompts per day | **30,000** | 3,000 × 10 |
| Prompts per month | **900,000** | 30 days |
| Busiest hour | 15% of the day: **4,500 prompts, 1.25 per second** | Evening and deadline peaks |
| Average model latency | 31.2 s | Balanced, from the evaluation |

**TODO:** check these against real usage once the app is deployed. The plan scales linearly. Twice
as many prompts means twice the coins and twice the threads.

## 4. Today's setup and where it breaks

`gunicorn.conf.py` runs **one worker with 4 threads** on a 1 GB plan. Each request holds a thread
for the whole model call, so the server can work on only 4 prompts at once.

- **Capacity today:** 4 threads ÷ 31.2 s per prompt ≈ 0.13 prompts per second, or **about 460
  prompts per hour**.
- **Users that supports:** about 460 ÷ 15% ≈ 3,000 prompts per day, or **about 1,000 registered
  users** under the assumptions above.
- **Needed at 10,000 users:** 1.25 prompts per second × 31.2 s ≈ **40 prompts in progress at the
  busiest time** (Little's law). Slow answers can hold a thread for up to 120 s per model, so plan
  for about **80 at once**.

So the first limit is **threads waiting on Lumen**, not CPU or memory. The server's own work per
prompt (9 ms of embedding, a few database queries) is small. At 1.25 prompts per second that is
about 1% of one CPU.

### Bottlenecks, in the order we would hit them

| # | Bottleneck | What happens | Fix |
|---|---|---|---|
| 1 | **Threads waiting on model calls** | Above ~460 prompts an hour, requests queue and then time out | Raise `GUNICORN_THREADS`. Threads mostly wait on the network, and the embedding model is shared inside a worker, so extra threads cost little memory. Run 2 instances of about 40 threads each. Later: async views (Django ASGI with an async HTTP client) so one process can hold hundreds of waiting calls |
| 2 | **Lumen coin pool and capacity** | The server sends every prompt with one Lumen key, so all users share that key's pool. On a student pool (+0.10 coins an hour), Balanced routing gets about **120 prompts an hour, roughly 1,000 users**: about the same limit as the server's threads. 10,000 users need about 1 coin an hour, **10 times the student refill**. A spent pool stops every request. Lumen also serves DeepSeek at only about 11 tokens per second, and its rate limits are unknown | Section 4a lists the options. We assume no larger pool and unknown rate limits, so the plan uses per-user keys on campus and a second provider beyond them |
| 3 | **Memory per worker** | Each gunicorn worker loads PyTorch and the embedding model: about 400 MB. More workers multiply that | Scale with threads and instances, not workers per instance. If needed, move the classifier into its own small service shared by all web instances |
| 4 | **Database queries on every prompt** | Each prompt runs a rate-limit count, a monthly spending sum, and a cache lookup that compares the full prompt text. The spending sum grows with each user's requests that month | Add an indexed hash of the prompt for the cache lookup. Keep a running monthly total per user instead of summing every time. Turn on persistent connections (`CONN_MAX_AGE`) and use the host's connection pooler |
| 5 | **Database size** | `RequestLog` keeps the prompt and the answer: roughly 2 KB a row, so about 1.8 GB a month at 900,000 prompts | A retention rule: keep costs and token counts, and delete prompt and answer text after 90 days. That holds the database near 5–6 GB |
| 6 | **Long timeouts** | A request can wait up to 3 × 120 s while trying three models, holding a thread the whole time | Lower `ROUTER_TIMEOUT_SECONDS` (about 60 s) once the slow DeepSeek latency on Lumen is understood. Return an error rather than holding the thread |

### 4a. Options when one coin pool is not enough

| Option | Who it serves | Pros | Cons |
|---|---|---|---|
| **A larger project pool from NCSA** | UIUC users | No code changes | Not confirmed, so this plan doesn't count on it. Still UIUC only |
| **Each user brings their own Lumen key** | UIUC users | Each user spends their own pool. Even a daily user (10 prompts a day, about 300 a month, about 0.25 coins) uses a few percent of a student's 72 coins | Users' keys must be stored encrypted and never logged (see [security.md](security.md)). Needs a key field in the profile and a code change in `router/llm.py` |
| **A commercial provider beside Lumen** | Everyone, including users outside UIUC | No pool limit. Failover across providers through the `providers` registry | Costs dollars per prompt. Needs a second provider in `router/llm.py` and new benchmark numbers for its models |
| **Lower per-user budgets** | UIUC users | Already built (monthly budget, 429) | Spreads a small pool thinly. Doesn't raise the total |

**Recommendation:** on campus, each user brings their own Lumen key, so each person spends their own
pool and no single key's rate limit carries everyone. For a public product, add a commercial
provider, and keep Lumen as the free option for UIUC accounts. This holds whatever NCSA's pool sizes
and rate limits turn out to be.

The cache is per user and needs an exact match, so its hit rate will stay modest. A cache shared
across users would save more but could show one user's answer to another. We leave it per user for
privacy (see [security.md](security.md)).

## 5. Hosting cost

Prices checked on 2026-11-30 from the hosts' public pricing pages. They change often, so check them
again before choosing.

| Option | Today (class demo, about 20 users) | 10,000 users | Notes |
|---|---|---|---|
| **Render** | 1 CPU / 2 GB plan, about **$25 a month** (the 512 MB plan is too small) | 2 × 1 CPU / 2 GB ≈ **$50 a month**, plus Postgres | Fixed price per instance. Allows the long requests the router needs. **TODO:** Postgres plan price |
| **Railway** | Usage-based: about $10 per GB of memory and $20 per vCPU per month. A mostly idle 1 GB service comes to roughly **$10–15 a month** on the $5 Hobby plan | 2 × (1 vCPU, 1.5 GB) ≈ **$70 a month**, plus Postgres and outbound traffic at $0.05 per GB | Pay per second. Cheapest while traffic is small. **TODO:** confirm its request-timeout limit |
| **Campus or a laptop** | Free | Not suitable | No uptime guarantee, no HTTPS without extra setup. Lumen is reachable off campus, so a public host works ([deployment.md](deployment.md)) |

**TODO:** pick one host with Hriday, who is setting up the deployment, and replace the estimates
with the plan's actual price.

## 6. Total monthly cost at 10,000 users

900,000 prompts a month, Balanced routing unless stated, 20% cache hits assumed.

| Item | Always GLM | **ModelMesh Balanced** | Balanced with a 20% cache hit rate |
|---|---|---|---|
| Model calls (coins) | 1,613 | **747** | **598** |
| Hosting, 2 instances (USD) | $50–70 | $50–70 | $50–70 |
| Postgres (USD) | **TODO** | **TODO** | **TODO** |

- Routing saves about **866 coins a month** (54%) compared with sending everything to GLM. The
  cache saves about 150 more.
- Hosting costs about the same whichever strategy we use, because the server mostly waits on
  Lumen. The slow strategies (always DeepSeek) need more threads for the same traffic.
- **747 coins a month is about 10 times one student pool** (about 72 coins a month). At this scale,
  a single shared key only works with a much larger pool, or with one of the options in section 4a.
- **TODO:** coins can't be bought, so there is no dollar total for Lumen. For a public version, add a
  USD row priced with a commercial provider, and a per-user cost (total ÷ 10,000).

## 7. Scaling plan, step by step

| Stage | Users | Prompts a month | Setup | Main change |
|---|---|---|---|---|
| Now | up to ~1,000 | up to ~90,000 | 1 instance, 1 worker, 4 threads, 1 GB | none: the current `gunicorn.conf.py` |
| Step 1 | ~1,000–3,000 | ~270,000 | 1 instance, 1 worker, 16–20 threads, 2 GB | Raise `GUNICORN_THREADS`. Add the prompt-hash index and `CONN_MAX_AGE` |
| Step 2 | ~3,000–10,000 | ~900,000 | 2 instances behind the host's load balancer, about 40 threads each, managed Postgres | Running monthly totals, a 90-day text retention rule, a lower model timeout. **Coins:** per-user Lumen keys or a larger project pool, since one student pool runs out near 1,000 users |
| Step 3 | beyond 10,000, or outside UIUC | millions | Async views or a job queue, the classifier as its own service, a commercial provider beside Lumen | Lumen only serves UIUC accounts, so a public version needs a paid provider. Failover across providers through the `providers` registry. Redis if limits and the cache have to be shared across many instances |

## 8. Open items

- [x] Student coin pool: 10 coins, +0.10 an hour (checked on a team member's profile, 2026-11-30).
- [ ] Optional: ask NCSA about a larger project pool and rate limits per key. The plan assumes neither (section 1), so a reply only updates those assumptions.
- [ ] Dollar prices for comparable commercial models, for a public version.
- [ ] Decide between a shared key and per-user Lumen keys (with Srinath and Hriday).
- [x] `LUMEN_BASE_URL` now defaults to `lumen.computes.illinois.edu` (the old address also still works).
- [x] Host for the class demo: Render's free web service and free Postgres ([deployment.md](deployment.md)).
- [ ] Real cache hit rate and prompts per user from the deployed app.
- [ ] Load test: send concurrent prompts to the deployed app with the mock provider to confirm the
      threads-per-instance numbers in section 4.

## Sources

- Benchmark and evaluation numbers: [ai_plan.md](ai_plan.md), [eval/router_eval.md](eval/router_eval.md).
- Server memory and timeouts: [deployment.md](deployment.md), `gunicorn.conf.py`.
- Lumen coins: Lumen help pages, <https://lumen.ncsa.illinois.edu/help/>, and the student pool shown
  on a team member's Lumen profile page (2026-11-30).
- Render plans: <https://render.com/pricing>, <https://render.com/docs/compute-plans>.
- Railway rates: <https://railway.com/pricing>, <https://docs.railway.com/pricing/plans>.
