# Deployment

How ModelMesh runs in production. Part 5.1 of the final submission. The cost comparison and the
10,000-user scaling plan are in their own write-up, [cost_scaling.md](cost_scaling.md) (Omkar); the
full security write-up is [security.md](security.md) (Manoj).

**Live URL:** https://modelmesh-1cul.onrender.com (Render free plan, deployed 2026-12-08 from `render.yaml`).
It sleeps after 15 minutes without visitors, so the first page can take about a minute.

## Approach: a public host

The app can run on an ordinary public host. Its one outside dependency, UIUC Lumen, is reachable off
campus: `lumen.ncsa.illinois.edu` resolves to a public NCSA address (141.142.227.70), and on
2026-11-21 a request from a home internet connection (not the campus network or VPN) got Lumen's normal
"Missing or malformed Authorization header" reply. A local-only deployment is therefore not needed. Lumen has since moved to
`lumen.computes.illinois.edu`, which the app now uses by default; the old address still answers.

## What the server needs

Measured on 2026-11-21 and again on 2026-12-08 (MacBook Air M1, Python 3.13, `DJANGO_DEBUG=false`, gunicorn):

| Measurement | Result |
|---|---|
| Django alone | about 48 MB of memory |
| One gunicorn worker with the router's embedding model loaded | **about 400 MB** (392 MB after start-up) |
| Whole server on 2026-12-08 (main process + worker, after three routing decisions, macOS memory footprint) | **about 400 MB** (19 MB + 382 MB) |
| First routing decision when the model is not yet loaded | about 14 s |
| Each routing decision after that | about 11 ms |
| PyTorch on disk (macOS build) | 626 MB. Linux servers get the smaller CPU-only build |

So:

- **Memory:** about 400 MB in use. The class demo runs on Render's free 512 MB plan, with about
  100 MB to spare, one worker and memory-saving settings in `render.yaml`. A plan with 1 GB leaves room
  for traffic and is the choice for real use.
- **CPU:** one shared CPU is enough. The large language models run on Lumen; the server only runs
  Django and the small embedding model. No GPU is needed.
- **Disk:** about 1.5 GB for the installed packages and the 90 MB embedding model, which `build.sh`
  downloads during the build so the server doesn't fetch it at every start.
- **Request timeout:** the router waits up to 120 s for each model and may try three, so the host must
  allow long requests, or `ROUTER_TIMEOUT_SECONDS` should be lowered. Hosts that cut requests at 30 s
  will break slow answers.
- **Database:** a hosted Postgres database through `DATABASE_URL`. Most hosts wipe local files on every
  deploy, which would delete a SQLite database.

## Files that set this up

| File | Purpose |
|---|---|
| `gunicorn.conf.py` | One worker with 4 threads (fits in about 0.5 GB), a 400 s timeout, the port from `$PORT`, and a warm-up that loads the embedding model at start-up so the first user doesn't wait 14 s |
| `Procfile` | Start command (`gunicorn modelmesh.wsgi`) and a release step that runs `migrate` |
| `render.yaml` | Render Blueprint: the free web service, a free Postgres database and all environment variables, created in one step |
| `build.sh` | Build step: install packages, download the embedding model, `collectstatic`, `migrate`, and an optional admin account |
| `.python-version` | Python 3.13 |
| `requirements.txt` | Adds gunicorn, WhiteNoise, Postgres support, and the CPU-only PyTorch index (Linux servers get `torch 2.15.0+cpu`, checked with a pip dry run) |
| `modelmesh/settings.py` | Production settings, listed below |

## Production settings

When `DJANGO_DEBUG=false`:

- The app refuses to start without `DJANGO_SECRET_KEY`, so the public development key can't be used in
  production.
- Only hosts in `DJANGO_ALLOWED_HOSTS` are served; any other `Host` header gets a 400. On Render, the
  service's own address (`RENDER_EXTERNAL_HOSTNAME`) is added automatically.
- HTTP redirects to HTTPS, session and CSRF cookies are HTTPS-only, and HSTS is on (one hour by default).
- WhiteNoise serves the static files (CSS) collected into `staticfiles/`.
- Errors show a plain error page, never a debug page with settings or code.

Logging goes to the console, which hosts collect. Each request logs its ID, source, model, status and
time, never the prompt or the answer.

## Environment variables for production

| Variable | Example | Notes |
|---|---|---|
| `DJANGO_DEBUG` | `false` | Required |
| `DJANGO_SECRET_KEY` | 50+ random characters | Required. Generate with `python -c "import secrets; print(secrets.token_urlsafe(50))"` |
| `DJANGO_ALLOWED_HOSTS` | `modelmesh.example.com` | Required, except on Render, which supplies the address. Comma-separated |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | `https://modelmesh.example.com` | Required for forms over HTTPS, except on Render |
| `DATABASE_URL` | `postgres://user:pass@host:5432/db` | Usually set by the host when you add Postgres |
| `LUMEN_API_KEY` | (secret) | Needed for real answers. Set it in the host's settings, never in the repo |
| `WEB_CONCURRENCY`, `GUNICORN_THREADS`, `GUNICORN_TIMEOUT` | `1`, `4`, `400` | Optional. Each extra worker needs about 400 MB more memory |
| `DJANGO_SECURE_SSL_REDIRECT` | `true` | Optional. Only set `false` for a local test without HTTPS |
| `DJANGO_SUPERUSER_USERNAME`, `DJANGO_SUPERUSER_EMAIL`, `DJANGO_SUPERUSER_PASSWORD` | (your choice) | Optional. The build creates this admin account, for hosts without a shell |

## Deploying

### On Render (used for the class demo)

`render.yaml` sets up everything, on the free plan:

1. Sign in at render.com with GitHub and allow it to read `Hriday-A/ModelMesh`.
2. **New → Blueprint**, choose the repository, branch `main`. Render reads `render.yaml` and shows a
   web service (`modelmesh`) and a database (`modelmesh-db`).
3. Enter `LUMEN_API_KEY` when asked. The secret key and `DATABASE_URL` are filled in automatically.
4. Optional, for an admin account: add `DJANGO_SUPERUSER_USERNAME`, `DJANGO_SUPERUSER_EMAIL` and
   `DJANGO_SUPERUSER_PASSWORD` on the web service, then deploy again.
5. **Apply**. The first build takes several minutes because of PyTorch. Later pushes to `main`
   redeploy on their own.

Free-plan limits: the service sleeps after 15 minutes without visitors and takes about a minute to
wake, so open the site shortly before a demo. The free database expires after a set period; upgrade
it or create a new one before then.

### On another host

1. Create a web service from `https://github.com/Hriday-A/ModelMesh`, branch `main`.
2. Build command: `./build.sh`. Start command: `gunicorn modelmesh.wsgi` (hosts that read the
   `Procfile` find it there).
3. Add a Postgres database and make sure `DATABASE_URL` is set on the web service.
4. Set the environment variables above.
5. Deploy.

### Checking the deployment

- the home page loads over HTTPS with its styling
- sign up, log in, and send a Playground prompt that gets a real answer from Lumen
- **Explain & rate** shows the model scores, and **Routing → Try a test prompt** works
- **History**, **Usage** and **Providers** load
- the host's logs show the start-up and one line per request

## Tested locally in production mode

On 2026-11-21, with `DJANGO_DEBUG=false`, a separate database and gunicorn started from
`gunicorn.conf.py`:

| Check | Result |
|---|---|
| `manage.py check --deploy` with a secret key and allowed hosts | Passes (also an automated test) |
| Starting without `DJANGO_SECRET_KEY` | Refuses to start (also an automated test) |
| Home page, and the CSS through WhiteNoise | 200 |
| Security headers | `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: same-origin` |
| Request with an unknown host | 400 |
| Missing page | Plain 404 with no debug details |
| Sign-up behind HTTPS (`X-Forwarded-Proto: https`) | Redirects to the Playground; the session cookie is `Secure` and `HttpOnly` |
| Playground prompt through the router, without a Lumen key | Saved as an error with "No Lumen API key found", answered in 147 ms because the model was preloaded |
| Worker memory after start-up | 392 MB |

## Checked on the live site (2026-12-08)

| Check | Result |
|---|---|
| Home, login, sign-up and admin login pages | 200 |
| CSS through WhiteNoise | 200 |
| `http://` address | 301 redirect to `https://` |
| Security headers | `Strict-Transport-Security`, `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: same-origin` |
| Request with an unknown host | Refused (403 from Render) |
| Missing page | Plain 404 |
| Playground while logged out | Redirects to log-in |
| `POST /api/chat` without a key | 401 with a JSON error (the API-key lookup reaches Postgres) |
| CSRF cookie | `Secure`, `SameSite=Lax` |
| Sign-up with a test account | Redirects to the Playground |
| Playground prompt "Explain recursion in two sentences." (Balanced) | **Real Lumen answer** from DeepSeek V4 Flash in 3.0 s, 169 tokens, 0.000044 coins. Router reason: simple chat, chance of a good answer Ornith 54% / DeepSeek 77% / GLM 77% |
| History, request detail, **Explain & rate**, API Keys, Profile, Usage, Providers, Routing (logged in) | 200; the explanation page shows all three models' scores |
