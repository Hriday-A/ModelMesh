# Deployment

How ModelMesh runs in production. Part 5.1 of the final submission. The cost comparison and the
10,000-user scaling plan are in their own write-up, [cost_scaling.md](cost_scaling.md) (Omkar); the
full security write-up is [security.md](security.md) (Manoj).

**Live URL:** not deployed yet. Add it here and in the README once the host is set up.

## Approach: a public host

The app can run on an ordinary public host. Its one outside dependency, UIUC Lumen, is reachable off
campus: `lumen.ncsa.illinois.edu` resolves to a public NCSA address (141.142.227.70), and on
2026-11-21 a request from a home internet connection (not the campus network or VPN) got Lumen's normal
"Missing or malformed Authorization header" reply. A local-only deployment is therefore not needed.

## What the server needs

Measured on 2026-11-21 (MacBook Air M1, Python 3.13, `DJANGO_DEBUG=false`, gunicorn):

| Measurement | Result |
|---|---|
| Django alone | about 48 MB of memory |
| One gunicorn worker with the router's embedding model loaded | **about 400 MB** (392 MB after start-up) |
| First routing decision when the model is not yet loaded | about 14 s |
| Each routing decision after that | about 11 ms |
| PyTorch on disk (macOS build) | 626 MB. Linux servers get the smaller CPU-only build |

So:

- **Memory:** choose a plan with **at least 1 GB**. A 512 MB plan is too small.
- **CPU:** one shared CPU is enough. The large language models run on Lumen; the server only runs
  Django and the small embedding model. No GPU is needed.
- **Disk:** about 1.5 GB for the installed packages and the 90 MB embedding model, which is downloaded
  from Hugging Face the first time the server starts.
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
| `build.sh` | Build step: install packages, `collectstatic`, `migrate` |
| `.python-version` | Python 3.13 |
| `requirements.txt` | Adds gunicorn, WhiteNoise, Postgres support, and the CPU-only PyTorch index (Linux servers get `torch 2.15.0+cpu`, checked with a pip dry run) |
| `modelmesh/settings.py` | Production settings, listed below |

## Production settings

When `DJANGO_DEBUG=false`:

- The app refuses to start without `DJANGO_SECRET_KEY`, so the public development key can't be used in
  production.
- Only hosts in `DJANGO_ALLOWED_HOSTS` are served; any other `Host` header gets a 400.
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
| `DJANGO_ALLOWED_HOSTS` | `modelmesh.example.com` | Required. Comma-separated |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | `https://modelmesh.example.com` | Required for forms over HTTPS |
| `DATABASE_URL` | `postgres://user:pass@host:5432/db` | Usually set by the host when you add Postgres |
| `LUMEN_API_KEY` | (secret) | Needed for real answers. Set it in the host's settings, never in the repo |
| `WEB_CONCURRENCY`, `GUNICORN_THREADS`, `GUNICORN_TIMEOUT` | `1`, `4`, `400` | Optional. Each extra worker needs about 400 MB more memory |
| `DJANGO_SECURE_SSL_REDIRECT` | `true` | Optional. Only set `false` for a local test without HTTPS |

## Deploying

The setup works on any host that runs a Python web service from a GitHub repository (for example Render
or Railway). Check the plan's memory limit and request timeout before choosing.

1. Create a web service from `https://github.com/Hriday-A/ModelMesh`, branch `main`, on a plan with at
   least 1 GB of memory.
2. Build command: `./build.sh`. Start command: `gunicorn modelmesh.wsgi` (hosts that read the
   `Procfile` find it there).
3. Add a Postgres database and make sure `DATABASE_URL` is set on the web service.
4. Set the environment variables above.
5. Deploy. The first build takes several minutes because of PyTorch.
6. Create an admin account in the host's shell: `python manage.py createsuperuser`.
7. Check the deployment:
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

Not tested yet: a live Lumen answer on the deployed site, which needs the host and a Lumen key.
