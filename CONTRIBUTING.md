# Contributing

Thanks for working on this platform. It's a Django 6.1 host for small,
self-contained "sub web apps" with a shared, token-driven design system. This
guide covers local setup, the tools, and the conventions that keep the codebase
consistent.

New to the structure? Read [ARCHITECTURE.md](ARCHITECTURE.md) first, and
[docs/adding-a-subapp.md](docs/adding-a-subapp.md) if you're adding a tool.

---

## Development setup

Use Python 3.12+ and Node.js 26 LTS.

```bash
# Virtual environment
python -m venv .venv
source .venv/bin/activate                 # Windows: .venv\Scripts\activate

# Python deps — the -dev set installs the runtime set too, plus pytest + ruff
python -m pip install -r requirements-dev.txt

# Environment
cp -n .env.example .env
python -c "import secrets; print(secrets.token_urlsafe(64))"   # paste into SECRET_KEY

# Frontend build
npm ci --ignore-scripts
npm run build:css

# Database + server
.venv/bin/python manage.py migrate
.venv/bin/python manage.py runserver
```

Always use the project's interpreter (`.venv/bin/python`) for `manage.py` and
tooling. The default environment is `dev` (`DJANGO_ENV=dev`), which enables
`DEBUG` and a permissive host list. If `SECRET_KEY` is blank, each development
process generates its own key. Set it in `.env` to keep sessions across restarts.

> The compiled stylesheet `assets/dist/app.css` is **git-ignored**. If pages
> render unstyled, you haven't built the CSS yet.

---

## Building & watching the CSS

The design system is Tailwind CSS v4, compiled from `assets/css/app.css` to
`assets/dist/app.css` via the scripts in `package.json`:

```bash
npm run build:css     # one-off, minified build
npm run watch:css     # rebuild on change — keep running while editing templates
```

Tailwind scans both `templates/` and `apps/` for class names (configured with
`@source` in `app.css`), so **any** new class you use in a template — or in a
`SubApp`'s metadata strings — must trigger a rebuild to appear. When in doubt,
re-run `build:css`.

Do **not** hand-edit `assets/dist/app.css`; it is generated. Edit
`assets/css/app.css` (tokens + component classes) instead.

---

## Testing

Tests use **pytest** with **pytest-django**; HTTP calls are mocked with the
[`responses`](https://github.com/getsentry/responses) library so the suite never
hits real APIs. Configuration lives in `pyproject.toml`
(`[tool.pytest.ini_options]`): the Django settings module is `config.settings`,
and pytest collects `tests.py`, `test_*.py`, and `*_test.py`.

Shared fixtures live in `conftest.py`. They keep the suite **deterministic and
offline**: an `override_settings`-based fixture injects fake `WEBLOCATE` /
`SIMILAR` service config (clearly-fake `.test` / `.invalid` hosts) so the
sub-apps believe they're "configured" without touching your real `.env`, and the
`responses` fixture mocks outbound `requests`. Tests register `responses` mocks
against the exact fake URLs the fixtures expose; DNS resolution
(`socket.getaddrinfo`) is monkeypatched per-test.

```bash
pytest                       # whole suite (quiet — addopts = -q)
pytest apps/weblocate        # one app
pytest -k lookup             # by keyword
pytest -vv                   # verbose, override the quiet default
```

Guidelines:

- Mock every outbound request with `responses` (or `responses.activate`); a test
  must not depend on network access or live credentials.
- Cover the **graceful-degradation** paths too: the "not configured" state
  (blank keys) and upstream failures/timeouts should render friendly results,
  not 500s.
- Keep views stateless — test the pure helper functions
  (`lookup`, `recommend`, `_resolve`, `_is_public`, …) directly where you can.

---

## Linting & formatting

[ruff](https://docs.astral.sh/ruff/) handles both linting and formatting. Config
is in `pyproject.toml`: line length **100**, target **py312**, rule sets
`E, F, I, UP, B, DJ` (pycodestyle, pyflakes, isort, pyupgrade, bugbear, and
Django-specific checks), with `E501` ignored. `staticfiles/`, `node_modules/`,
and `assets/` are excluded.

```bash
ruff check .            # lint
ruff check . --fix      # lint + autofix the safe ones
ruff format .           # format
```

Run both before opening a PR. Imports are sorted by ruff's isort rules — let the
tool order them rather than doing it by hand.

---

## Conventions

### Project layout

- All Python apps live under `apps/` and are referenced by dotted path
  (`apps.weblocate`). Give each `AppConfig` a short `label`.
- `config/` is project configuration, not an app. Settings are split into
  `base/dev/prod` and selected by `DJANGO_ENV` — put shared, secret-free
  defaults in `base.py`, never environment assumptions.
- Read configuration through `python-decouple`'s `config(...)` with a sensible
  default; don't read `os.environ` directly in app code.

### Sub-apps

- A sub-app registers itself from `AppConfig.ready()` via
  `registry.register(SubApp(...))` — **import `registry` inside `ready()`**, not
  at module top level.
- Set `app_name` in `apps/<slug>/urls.py`. The root URL configuration mounts
  that module at `/<slug>/` when Django loads the app from `SUBAPPS`.
- Don't edit the hub or nav to add an app — the registry drives both. See
  [docs/adding-a-subapp.md](docs/adding-a-subapp.md).

### Views & external services

- Keep views **stateless** across requests — no per-request data on `self`.
- Every outbound `requests` call **must** pass `timeout=settings.HTTP_TIMEOUT`.
- Catch failures **narrowly** (`requests.RequestException`, `ValueError`, …) and
  surface friendly messages; never let an upstream hiccup become a 500.
- When API credentials are absent, render the app's **"not configured"** state
  rather than raising.
- Validate untrusted input — e.g. WebLocate rejects private/reserved IPs before
  querying upstream (SSRF defense-in-depth). Follow that posture.

### Templates & design system (required)

The design system is already built — **use it, don't reinvent it or hardcode
colors.**

- Pages `{% extends "base.html" %}` and put content in `{% block content %}`.
- Use the component classes (`.container-app`, `.card`, `.surface`, `.btn`
  + variants, `.input`, `.badge`, `.chip`, `.kv`, `.state`, `.skeleton`,
  `.spinner`) and **semantic tokens** (`bg-bg`, `bg-surface`, `text-text`,
  `text-muted`, `border-border`, `text-primary`, `rounded-card`, `font-display`,
  `font-mono`) — never raw hex values.
- The shared stylesheet maps every `data-accent` value to the brand color.
- Icons are inline SVG via
  `{% include "components/icon.html" with name="…" class="size-5" %}` — **never
  emoji.**
- Accessibility is required: a `<label>` for every input, `aria-label` on
  icon-only buttons, `alt` text on images, sequential headings,
  `{% csrf_token %}` in POST forms, and `target="_blank" rel="noopener"` on
  external links.
- Match the quality bar of `templates/core/home.html`: generous 4/8px spacing,
  responsive down to ~375px, and correct in **both** light and dark themes
  (which comes for free if you stick to tokens).

### Commits & pull requests

- Keep changes focused; a sub-app change shouldn't churn unrelated files.
- Before pushing: `ruff check .`, `ruff format .`, `pytest`, and
  `npm run build:css` if you touched any template classes or styles.
- Describe the change and, for UI work, note that you checked it in both themes
  and at a narrow width.

---

## Running the container

A production-style container build lives in `Dockerfile` (multi-stage: a
`node` stage builds the CSS, a `python` stage runs gunicorn via
`docker/entrypoint.sh`), with `docker-compose.yml` for a single-host run. It
forces `DJANGO_ENV=prod`, so set `SECRET_KEY` and `ALLOWED_HOSTS` in `.env` before
`docker compose up --build`. The local Compose configuration uses loopback HTTP
by default. See the [Docker section in the README](README.md#docker).

---

## Handy commands

```bash
.venv/bin/python manage.py runserver          # Dev server
.venv/bin/python manage.py migrate            # Apply migrations
.venv/bin/python manage.py createsuperuser    # Admin user (admin at /admin/)
.venv/bin/python manage.py startsubapp shorten --name "Shorten" --icon link
npm run build:css        # Build CSS
npm run watch:css        # Watch CSS
pytest                   # Tests
ruff check . --fix       # Lint + autofix
ruff format .            # Format
```
