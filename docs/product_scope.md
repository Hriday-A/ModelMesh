# ModelMesh: updated product scope

INFO 490 · P2-A3 first draft, with the Differentiation section added for P2-A4 · Team ModelMesh (Team 7)

## Finalized startup idea

**ModelMesh: An Intelligent AI Gateway.** ModelMesh is a web application that sits between an application and several AI models and chooses which model answers each prompt. Users send prompts from a web Playground or through one API. A trained router picks a model for the priority they choose (Balanced, Cheapest, Fastest or Best quality), ModelMesh moves to the next model when one fails, and it records the model, cost, latency and reason for every request.

## Problem

Most applications that use AI are wired to a single model, often the most expensive one. A short factual question costs as much as a hard coding problem, and when that one provider is slow or down, the whole application stops working. Each application also has to handle its own keys, spending and error handling.

## Target users

Students, student organizations and small developer teams who build with AI on budgets of a few dollars a month and don't have time to build routing, fallback and monitoring themselves.

## Three planned core features

1. **Smart routing.** A trained classifier predicts each model's chance of giving a good answer to the prompt. ModelMesh combines that chance with each model's measured cost and speed for the user's priority and sends the request to the best fit. Every answer shows why that model was chosen, and users' star ratings adjust future choices.
2. **Failover and a model registry.** A registry of providers and models with their prices and health status. When the chosen model fails, the request moves to the next model without breaking the user's application.
3. **Usage tracking with limits and caching.** A usage dashboard (requests, cost, latency, cache hit rate and CSV export), per-user rate limits and monthly budgets, and reuse of stored answers when the same prompt is sent again.

Accounts, API keys, the Playground and request history support all three features.

## Changes since P2-A2

The idea, problem, target users and screens are the same as in our P2-A2 submission. Two parts of how we build it changed:

1. **Routing is learned instead of rule-based.** P2-A2 planned keyword-based task categories with a weighted score, because a trained classifier seemed harder to build and explain. We changed this so routing is a measurable AI feature. The router now turns each prompt into an embedding with a small Hugging Face model (`all-MiniLM-L6-v2`), and one scikit-learn logistic regression per model predicts the chance of a near-perfect answer (judge score 9 or 10). It is trained on 196 public-benchmark prompts that all three models answered and an LLM judge scored. Keyword rules remain as the fallback and as overrides that staff can set. On 40 held-out prompts, the Balanced priority kept 78% near-perfect answers at 46% of the cost of always using the largest model; keyword rules alone reached 70%. Details: [AI plan](ai_plan.md).
2. **The models run on UIUC Lumen.** Instead of several commercial providers, ModelMesh routes between three open-weight models of different sizes served by Lumen: Ornith 1.0 35B, DeepSeek V4 Flash and GLM 5.3. Costs are counted in Lumen coins. Because all three models run on one provider for now, failover moves between models, not between providers.

The app also adds a few links beyond the wireframes: the Usage dashboard links to the Quotas & cache page, the Playground and request detail pages link to the router's explanation page (Screen 12), and a list of routed requests is at `/routing/requests/`.

## Differentiation

Other tools also put one API in front of several models or pick a model for each prompt. The three closest are LiteLLM, OpenRouter and RouteLLM. Each solves part of the problem, for a different user.

| | LiteLLM | OpenRouter | RouteLLM | ModelMesh |
|---|---|---|---|---|
| What it is | Open-source gateway (proxy) that you host yourself | Hosted API for many models from many providers | Research framework for training routers | Web app with a trained router, for small teams |
| How it picks a model | Routing rules and fallbacks that you set in a config file | Auto Router picks per prompt, based on what OpenRouter users pick for similar tasks | Chooses between one strong and one weak model, trained on Chatbot Arena preferences | Predicts each of three models' chance of a good answer, then weighs cost and speed by the user's priority |
| Why a model was chosen | Logs which model answered | Reports which model answered | A score compared with a threshold, in code | Score table and reason for every request; star ratings adjust later picks |
| Budgets, rate limits, cache | Per virtual key; needs a database, and Redis to share the cache across servers | Prepaid credits; price caps per request | Not included | Per user, built in, kept in the app's own database |
| What a team must set up | Config file, database, often Redis | An account with credits | Python code and a pair of models | Sign up and send a prompt, or create one API key |

### Why our users would choose ModelMesh

- **It routes on answer quality.** The router predicts how likely each model is to answer this prompt well, then weighs cost and speed. On 40 held-out prompts, the Balanced priority kept 78% near-perfect answers at 46% of the cost of always using the largest model. Keyword rules alone reached 70% ([evaluation](eval/router_eval.md)). RouteLLM chooses between two models; ModelMesh ranks three and fails over in that order.
- **Every choice is explained and can be corrected.** The explanation page shows each model's chance of a good answer, its score and the cost saved. A 1–5 star rating changes later choices for that kind of prompt.
- **There is nothing extra to run.** Limits, budgets, caching and the usage dashboard are part of the app. LiteLLM offers more of these controls, but a student team would have to run and maintain its proxy, database and Redis.
- **It uses models the university already hosts.** ModelMesh runs on UIUC Lumen and counts spending in Lumen coins. There is no separate commercial account with prepaid credits, as OpenRouter requires.

### Where the alternatives are stronger

- LiteLLM and OpenRouter reach far more models and providers. ModelMesh's three models share one provider, so failover moves between models, not providers.
- LiteLLM has more mature controls for large organizations (teams, budgets per team, caching across many servers).
- RouteLLM's routers learn from far more preference data than our 196 judged prompts.

Sources (accessed 2026-11-30): [LiteLLM proxy docs](https://docs.litellm.ai/docs/simple_proxy/), [LiteLLM budgets and rate limits](https://docs.litellm.ai/docs/proxy/users), [OpenRouter Auto Router](https://openrouter.ai/docs/guides/routing/routers/auto-router), [OpenRouter: the new Auto Router](https://openrouter.ai/blog/announcements/introducing-the-new-auto-router/), [RouteLLM paper (ICLR 2025)](https://arxiv.org/abs/2406.18665), [LMSYS: RouteLLM](https://lmsys.org/blog/2024-07-01-routellm/).
