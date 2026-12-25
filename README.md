# Mazhar · Apps

> A hub for a growing collection of small, focused web apps — each does one thing well.

A [Django 6.1](https://www.djangoproject.com/) platform that hosts independent "sub web apps" behind a single shared shell (navigation, theme, footer) and an auto-listing home hub. Every sub-app registers itself; the hub and nav discover it automatically, so adding a new tool never means editing a central list of cards or routes.

Server-rendered Django templates, styled with a hand-built [Tailwind CSS v4](https://tailwindcss.com/) design system that adapts to dark and light themes from a single set of semantic tokens.

- **Live:** <https://prince004.pythonanywhere.com>
- **Architecture deep-dive:** [ARCHITECTURE.md](ARCHITECTURE.md)
- **Add your own sub-app:** [docs/adding-a-subapp.md](docs/adding-a-subapp.md)
- **Contributing / dev workflow:** [CONTRIBUTING.md](CONTRIBUTING.md)

---

## The apps

| App | What it does | URL | Category |
| --- | --- | --- | --- |
| **WebLocate** | Resolve a domain or IP address to its server's real-world location, ISP, organization, and local time. | [`/weblocate/`](https://prince004.pythonanywhere.com/weblocate/) | Network |
| **Similar** | Discover movies and TV series ranked by similarity to a title you love. | [`/similar/`](https://prince004.pythonanywhere.com/similar/) | Entertainment |

Each app degrades gracefully: if its upstream API credentials are absent, it renders a friendly "service not configured" state instead of erroring — so the platform runs end-to-end straight after cloning, even with no API keys.

### Screenshots

> **Note:** these screenshots predate the current redesign and show the older UI. They illustrate behaviour, not the current look.

| WebLocate — locate a server | WebLocate — locate your own (`my`) |
| --- | --- |
| ![WebLocate result for a domain](demo/ip_other.png) | ![WebLocate result for your own IP](demo/ip_my.png) |

| Similar — movie search | Similar — TV series search |
| --- | --- |
| ![Similar movie recommendations](demo/similar_movie.png) | ![Similar TV recommendations](demo/similar_tv.png) |

---

## Pull request checks and PythonAnywhere Free

[GitHub Actions](.github/workflows/ci-deploy.yml) runs the test matrix, security scans, Docker checks and a release build for pull requests. After a PR merges into `master`, the workflow verifies the merged commit and deploys it to PythonAnywhere Free. Direct pushes skip deployment.

Complete the [one-time production setup](docs/pythonanywhere-free.md) before the first merge. It covers Python 3.13, the WSGI loader, the `production` environment, secrets, health checks and rollback.

## Quickstart

Use Python 3.12+ for Django and Node.js 26 LTS for the Tailwind build.

```bash
# 1. Clone and enter the project
git clone https://github.com/Mazhar004/web-app.git
cd web-app

# 2. Create and activate a virtual environment
python -m venv .venv
source .venv/bin/activate           # Windows: .venv\Scripts\activate

# 3. Install Python dependencies (dev set pulls in the runtime set too)
python -m pip install -r requirements-dev.txt

# 4. Configure the environment
cp -n .env.example .env
# Generate a SECRET_KEY and paste it into .env:
python -c "import secrets; print(secrets.token_urlsafe(64))"

# 5. Build the CSS bundle (Tailwind v4 → assets/dist/app.css)
npm ci --ignore-scripts
npm run build:css

# 6. Apply migrations and run the dev server
.venv/bin/python manage.py migrate
.venv/bin/python manage.py runserver
```

Open <http://127.0.0.1:8000/>. The home hub lists every registered app.

> **Build the stylesheet before starting Django.** Git ignores `assets/dist/app.css`. Use `npm run watch:css` to rebuild it as you edit templates. For a production deployment outside Docker, run `npm run build:css` before `DJANGO_ENV=prod .venv/bin/python manage.py collectstatic --noinput`. Django collects the compiled bundle, images and JavaScript. The Tailwind source stays out of the static file manifest.

### Default `.env`

`.env.example` selects development settings with `DJANGO_ENV=dev`. In development, `ALLOWED_HOSTS` is permissive and each process generates a temporary key if `SECRET_KEY` is blank. Set a key in `.env` to keep signed sessions across restarts. Both apps show their "not configured" state until you fill in the [provider settings](#environment-variables).

---

## Docker

The Docker image runs Gunicorn with Django's production settings. Compose provides a local HTTP configuration for testing the image.

```bash
# 1. Configure the environment (prod settings require these)
cp -n .env.example .env
python -c "import secrets; print(secrets.token_urlsafe(64))"   # → SECRET_KEY in .env
# In .env set: SECRET_KEY=…, ALLOWED_HOSTS=localhost,127.0.0.1

# 2. Build and run
docker compose up --build
```

Open <http://127.0.0.1:8000/>.

- **Stage 1 (`node:26`)** installs the locked dependencies with `npm ci --ignore-scripts`, then runs `npm run build:css` to compile `assets/dist/app.css`.
- **Stage 2 (`python:3.15`)** installs the runtime requirements, copies the source plus the compiled CSS from stage 1, and runs as an unprivileged `appuser`.
- **`docker/entrypoint.sh`** runs `migrate` and `collectstatic`, then `exec`s **gunicorn** (`config.wsgi:application`) bound to `$PORT` (default `8000`, with `$WEB_CONCURRENCY` workers).

Compose sets `DJANGO_ENV=prod` and requires both `SECRET_KEY` and `ALLOWED_HOSTS`. It publishes port 8000 on loopback only. For local HTTP, Compose defaults `SECURE_SSL_REDIRECT` and `SECURE_COOKIES` to `False` so browsers can submit forms and retain WebLocate sessions.

When Docker shows a private gateway address for a direct localhost connection, WebLocate’s **my IP** shortcut asks IPGeolocation for Docker’s outbound public IP. This can differ from the browser’s IP when a VPN or proxy is in use. Compose enables this with `WEBLOCATE_LOCAL_SELF_LOOKUP`. Set it to `False` when serving remote users. The setting defaults to off outside Compose. Explicit private address searches remain blocked.

For HTTPS behind a trusted reverse proxy, set `SECURE_SSL_REDIRECT=True`, `SECURE_COOKIES=True` and the public hostname in `ALLOWED_HOSTS`. Configure the proxy to supply `X-Forwarded-Proto` and set `CSRF_TRUSTED_ORIGINS` if cross-origin form submissions are required. The standalone production image enables HTTPS redirects and secure cookies by default.

---

## Project structure

```
web-app/
├── manage.py                  # DJANGO_SETTINGS_MODULE defaults to config.settings
├── config/                    # Project configuration (not an app)
│   ├── settings/
│   │   ├── __init__.py        # Picks dev/prod from $DJANGO_ENV
│   │   ├── base.py            # Shared settings: apps, middleware, SUBAPPS, per-app config
│   │   ├── dev.py             # Local/CI: DEBUG, temporary key fallback, disk static
│   │   └── prod.py            # Hardened: HTTPS, secure cookies, HSTS, required SECRET_KEY
│   ├── urls.py                # Mounts each sub-app under its own prefix; hub at "/"
│   ├── wsgi.py · asgi.py
├── apps/
│   ├── core/                  # The hub + the sub-app registry (the platform's spine)
│   │   ├── registry.py        # SubApp dataclass + Registry singleton
│   │   ├── apps.py            # CoreConfig
│   │   ├── context_processors.py  # Exposes nav_subapps / branding to every template
│   │   ├── views.py           # HomeView — auto-lists registered apps
│   │   ├── urls.py
│   │   └── management/commands/    # `startsubapp` scaffolder lives here
│   ├── weblocate/             # Sub-app: IP / domain geolocation
│   │   ├── apps.py            # ready() registers the WebLocate SubApp
│   │   ├── views.py · urls.py
│   └── similar/               # Sub-app: movie / TV recommendations
│       ├── apps.py            # ready() registers the Similar SubApp
│       ├── views.py · urls.py
├── templates/
│   ├── base.html              # Shell: nav, theme toggle, footer, fonts, compiled CSS
│   ├── components/icon.html   # Inline SVG icon set (no emoji)
│   ├── core/home.html         # The hub
│   ├── weblocate/  ·  similar/    # Per-app templates
├── assets/
│   ├── css/app.css            # Tailwind v4 source (design tokens + components)
│   └── dist/app.css           # Compiled bundle (git-ignored — build it)
├── demo/                      # Screenshots (predate the redesign)
├── Dockerfile                 # Multi-stage: build CSS (node) → Python runtime
├── docker-compose.yml         # Local/single-host run (DJANGO_ENV=prod)
├── docker/entrypoint.sh       # migrate → collectstatic → exec gunicorn
├── .dockerignore
├── .env.example               # Copy to .env
├── conftest.py                # Shared pytest fixtures (offline, mocked APIs)
├── pyproject.toml             # ruff + pytest config
├── package.json               # Tailwind build scripts
├── requirements.txt           # Runtime deps
└── requirements-dev.txt       # + test & lint deps
```

---

## Tech stack

| Layer | Choice |
| --- | --- |
| Framework | Django 6.1, Python 3.12+ |
| Rendering | Server-rendered Django templates |
| Styling | Tailwind CSS v4 (CSS-first `@theme`), adaptive dark/light via `data-theme` |
| Static files | [WhiteNoise](https://whitenoise.readthedocs.io/) — hashed assets served by the app server |
| Outbound HTTP | `requests`, with a shared timeout on every call (`HTTP_TIMEOUT`) |
| Config | `python-decouple` — settings read from env / `.env` |
| WSGI server | Gunicorn (production) |
| Lint / format | [ruff](https://docs.astral.sh/ruff/) |
| Tests | pytest + pytest-django, `responses` for mocking HTTP |
| Database | SQLite (default; sessions only — the apps themselves are stateless) |

---

## Environment variables

Copy `.env.example` to `.env` and fill in values. Django reads settings through `python-decouple`. Process environment variables take precedence over `.env`, including `DJANGO_ENV`.

### Core

| Variable | Default | Notes |
| --- | --- | --- |
| `DJANGO_ENV` | `dev` | Use `prod` or `production` for production settings. Other values select development settings. |
| `SECRET_KEY` | _(empty)_ | Optional in development. **Required in production.** Generate with `python -c "import secrets; print(secrets.token_urlsafe(64))"`. |
| `DEBUG` | `False` | Forced `True` in dev, `False` in prod regardless of this value. |
| `ALLOWED_HOSTS` | _(empty)_ | Comma-separated hostnames. Dev permits all hosts. **Required in prod.** |
| `PLATFORM_NAME` | `Mazhar · Apps` | Brand shown in nav, footer, titles. |
| `PLATFORM_TAGLINE` | `A growing collection of small, useful web apps.` | Subtitle on the hub. |
| `TIME_ZONE` | `Asia/Dhaka` | Django `TIME_ZONE`. |
| `HTTP_TIMEOUT` | `8` | Seconds; applied to every outbound API request. |

### WebLocate (IP geolocation)

| Variable | Notes |
| --- | --- |
| `WEBLOCATE_IP_API_URL` | `https://api.ipgeolocation.io/v3/ipgeo` |
| `WEBLOCATE_IP_API_KEY` | [Get an IPGeolocation key](https://app.ipgeolocation.io/signup). |
| `WEBLOCATE_GEOCODE_API_URL` | `https://api.opencagedata.com/geocode/v1/json` |
| `WEBLOCATE_GEOCODE_API_KEY` | [Get an OpenCage key](https://opencagedata.com/users/sign_up) for an optional approximate address. |

WebLocate requires the IP service URL and key. An unavailable reverse geocoder leaves the primary result intact. The print link opens the selected lookup from the last five successful reports in your browser session.

### Similar (movie / TV recommendations)

| Variable | Notes |
| --- | --- |
| `SIMILAR_TASTE_API_URL` | `https://tastedive.com/api/similar` |
| `SIMILAR_TASTE_API_KEY` | Optional. [Request access from TasteDive](https://tastedive.com/account/api_access). |
| `SIMILAR_OMDB_API_URL` | `https://www.omdbapi.com/` |
| `SIMILAR_OMDB_API_KEY` | [Request an OMDb key](https://www.omdbapi.com/apikey.aspx). |

Similar requires the OMDb URL and key. When configured, TasteDive provides ranked lists for movies and series. Similar checks these suggestions against the original title’s genres and credits in OMDb, then ranks up to eight close matches. If OMDb cannot resolve the original title, the verified suggestions retain TasteDive’s order. Visitors can change the default **Most similar** order to sort by IMDb rating, vote count or year.

If TasteDive is unconfigured, fails without returning titles or provides suggestions that all fail the similarity filter, Similar can use [Wikipedia’s MoreLikeThis search](https://www.mediawiki.org/wiki/Help:CirrusSearch#Morelike). It resolves the searched title through OMDb, locates the English Wikipedia article by IMDb ID and finds related film and television articles. The [ranking code](apps/similar/related.py) considers provider relevance, shared source material, topics, genres, format, writers, directors and cast. A single broad genre or topic alone is insufficient. The page explains the matches. Titles with limited article coverage or ambiguous IMDb links may have fewer results or none.

Wikipedia needs no additional key. A cold Wikipedia search normally uses up to ten OMDb requests, including the original title. Checking a TasteDive list first can add up to eight requests. Each worker caches successful Wikipedia candidate lists and OMDb lookups by ID or original title for one hour. A TasteDive HTTP 403 pauses retries for three minutes. A successful empty TasteDive response shows “No matches found.”

Keep keys in your local `.env` or runtime environment. Restart Django after changing credentials. When using Compose, recreate the web container to reload its environment.

### Production-only (read by `prod.py`)

| Variable | Default | Notes |
| --- | --- | --- |
| `SECURE_SSL_REDIRECT` | `True` | Redirect HTTP to HTTPS. Local Compose defaults to `False`. |
| `SECURE_COOKIES` | `True` | Send session and CSRF cookies over HTTPS only. In Compose the default follows `SECURE_SSL_REDIRECT`. |
| `SECURE_HSTS_SECONDS` | `31536000` | HSTS max-age (1 year). |
| `CSRF_TRUSTED_ORIGINS` | _(empty)_ | Comma-separated origins, e.g. `https://your-domain.com`. |

---

## Adding a sub-app

Adding a tool is a self-contained step — no edits to the hub, nav, or routing tables. In short:

```bash
.venv/bin/python manage.py startsubapp shorten \
  --name "Shorten" --icon link --accent cyan
```

Add `"apps.shorten"` to `SUBAPPS` in `config/settings/base.py`, rebuild the CSS and restart Django. The root URL configuration mounts each registered app at `/<slug>/` automatically. See the [sub-app guide](docs/adding-a-subapp.md) for a complete walkthrough.

---

## Common commands

```bash
.venv/bin/python manage.py runserver        # Dev server
.venv/bin/python manage.py migrate          # Apply migrations
.venv/bin/python manage.py createsuperuser  # Admin login (admin at /admin/)
npm run build:css                           # One-off CSS build
npm run watch:css                           # Rebuild CSS on change
pytest                                      # Run the test suite
ruff check .                                # Lint
ruff format .                               # Format
```

---

## License & credits

Built by [Mazhar](https://github.com/Mazhar004) — a home for small, practical web apps. See the [portfolio](https://mazharhossain.com/).
