# Architecture

This document explains how the platform is put together: how settings are
selected per environment, how the sub-app registry lets new tools "drop in"
without central edits, how URLs are namespaced, how the adaptive design-token
system works, and how production is hardened.

The guiding idea is **a thin shared shell hosting many independent sub web
apps**. The shell (navigation, theme, footer, fonts, compiled CSS) and the home
hub are owned by `apps.core`. Each sub-app is a self-describing Django app that
plugs itself into the registry; the shell discovers it from there.

---

## 1. Layout at a glance

```
config/      Project configuration — NOT an app.
  settings/  base.py + dev.py + prod.py, chosen at import time by $DJANGO_ENV.
  urls.py    Root URLconf — mounts each sub-app under a prefix, hub at "/".
  wsgi.py    Gunicorn entrypoint (config.wsgi:application).

apps/
  core/      The platform spine: the registry, the hub view, the shared
             context processor, and the `startsubapp` scaffolder.
  weblocate/ A sub-app (IP / domain geolocation).
  similar/   A sub-app (movie / TV recommendations).

templates/   base.html shell + components + per-app templates.
assets/      Tailwind v4 source (css/app.css) → compiled bundle (dist/app.css).
```

Every Python app lives under the `apps/` package and is referenced with its
dotted path (`apps.core`, `apps.weblocate`, …). The `label` on each `AppConfig`
keeps Django's app registry keys short (`core`, `weblocate`, `similar`).

---

## 2. Settings: one module, environment-selected

`DJANGO_SETTINGS_MODULE` is always just `config.settings` (set in `manage.py`,
`wsgi.py`, and `asgi.py`). The package `__init__.py` does the branching:

```python
# config/settings/__init__.py
from decouple import config

_env = config("DJANGO_ENV", default="dev").strip().lower()
if _env in ("prod", "production"):
    from .prod import *
else:
    from .dev import *
```

- **`base.py`** — everything shared and environment-agnostic: installed apps,
  middleware, templates, the `SUBAPPS` list, the database, static-file storage,
  the shared `HTTP_TIMEOUT`, and the per-sub-app service config dicts
  (`WEBLOCATE`, `SIMILAR`). No secrets, no environment assumptions.
- **`dev.py`** — `DEBUG = True`, permissive `ALLOWED_HOSTS = ["*"]`, a random
  per-process `SECRET_KEY` if none is configured, console email backend,
  and WhiteNoise configured to serve assets straight from disk (no manifest,
  no `collectstatic` needed) with autorefresh.
- **`prod.py`** — `DEBUG = False` and **fail-fast**: it raises
  `ImproperlyConfigured` if `SECRET_KEY` or `ALLOWED_HOSTS` is missing. Adds the
  HTTPS / cookie / HSTS hardening (see §7) and a console logging config.

The settings loader and `base.py` both use `python-decouple`. A value in
the process environment takes precedence over the project's `.env` file.

### Per-sub-app service config

Rather than scattering `os.environ` reads through view code, each sub-app's
external-service settings are grouped into one dict in `base.py`:

```python
WEBLOCATE = {"IP_API_URL": config("WEBLOCATE_IP_API_URL", default=""), ...}
SIMILAR   = {"TASTE_API_URL": config("SIMILAR_TASTE_API_URL", default=""), ...}
```

Blank defaults are deliberate: a sub-app whose keys are empty renders a friendly
**"not configured"** state instead of raising, which keeps local dev and public
demos working with zero credentials.

---

## 3. The sub-app registry — the heart of the platform

The platform's defining feature is that **adding a new tool requires no edits to
the hub, the nav, or any central list of cards**. This is achieved with a tiny
in-memory registry plus Django's app-ready lifecycle.

### The pieces

**`apps/core/registry.py`** defines two things:

- `SubApp` — a frozen dataclass holding the display + routing metadata for one
  tool.
- `Registry` — a singleton (`registry`) that stores `SubApp`s by slug and can
  return them sorted, filtered to enabled, or grouped by category.

```python
@dataclass(frozen=True)
class SubApp:
    slug: str  # unique id, also the URL prefix by convention
    name: str  # display name (nav + hub card title)
    tagline: str  # one-liner under the title
    description: str  # longer blurb on the hub card
    url_name: str  # reversible route, e.g. "weblocate:index"
    icon: str = "sparkles"  # key into templates/components/icon.html
    accent: str = "indigo"  # optional accent metadata
    category: str = "Tools"  # groups apps; powers the hub filter chips
    order: int = 100  # sort order on the hub (lower = earlier)
    enabled: bool = True  # hide without deleting
    tags: tuple[str, ...] = ()  # searchable keywords on the hub
```

**Each sub-app registers itself** from its `AppConfig.ready()` — the hook Django
calls once, at startup, after all apps are loaded:

```python
# apps/weblocate/apps.py
class WeblocateConfig(AppConfig):
    name = "apps.weblocate"
    label = "weblocate"

    def ready(self):
        from apps.core.registry import SubApp, registry

        registry.register(
            SubApp(
                slug="weblocate",
                name="WebLocate",
                tagline="Pinpoint any server on Earth",
                description="Resolve a domain or IP address to its server's …",
                url_name="weblocate:index",
                icon="globe",
                accent="cyan",
                category="Network",
                order=10,
                tags=("ip", "geolocation", "dns", "network"),
            )
        )
```

`Registry.register` raises if a slug is already taken, so duplicate
registrations fail loudly rather than silently overwriting.

**A context processor exposes the registry to every template:**

```python
# apps/core/context_processors.py  (wired in TEMPLATES → context_processors)
def platform(request):
    return {
        "platform_name": settings.PLATFORM_NAME,
        "platform_tagline": settings.PLATFORM_TAGLINE,
        "nav_subapps": registry.enabled(),  # → the header nav in base.html
        "current_path": request.path,  # → active-link highlighting
    }
```

**The hub auto-lists everything.** `HomeView` (a `TemplateView`) just hands the
registry to the template:

```python
# apps/core/views.py
class HomeView(TemplateView):
    template_name = "core/home.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["subapps"] = registry.enabled()
        ctx["categories"] = registry.categories()
        return ctx
```

`templates/core/home.html` loops over `subapps` to render the cards (icon,
description, tags, category badge) and over `categories` to render the
filter chips. `templates/base.html` loops over `nav_subapps` for the header
links. **Neither template names any specific app** — they render whatever the
registry holds.

### Why this matters

To add a fully-integrated sub-app you only:

1. register a `SubApp` in the new app's `ready()`,
2. define a namespaced URL module at `apps/<slug>/urls.py`, and
3. add the app to `SUBAPPS` so Django runs `ready()` and mounts its routes.

The hub card, the category chip, and the nav link all appear automatically. No
"home page" code changes. See [docs/adding-a-subapp.md](docs/adding-a-subapp.md).

### Registration lifecycle

```
django startup
      │
      ▼
INSTALLED_APPS = DJANGO_APPS + SUBAPPS          (config/settings/base.py)
      │   Django imports each app and instantiates its AppConfig
      ▼
AppConfig.ready() runs once per app
   ├── apps.core         → defines the shared `registry` (module import)
   ├── apps.weblocate    → registry.register(SubApp(slug="weblocate", …))
   └── apps.similar      → registry.register(SubApp(slug="similar",   …))
      │
      ▼
`registry` now holds every SubApp, in memory, for the process lifetime
      │
      ├──────────────► context_processor `platform()` → nav_subapps (every page)
      └──────────────► HomeView.get_context_data()    → hub cards + categories
```

`registry.all()` returns apps sorted by `(order, name)`; `enabled()` filters out
any with `enabled=False`; `categories()` returns the distinct categories in
first-seen order (so the hub's filter chips stay stable).

---

## 4. URL namespacing

Each sub-app owns an application **namespace**. Its slug determines the route
prefix and Python module. The root URL configuration mounts the registered apps
automatically and adds the hub at `/` last.

```python
# config/urls.py
urlpatterns = [path("admin/", admin.site.urls)]
for subapp in registry.all():
    if subapp.slug != "core":
        urlpatterns.append(path(f"{subapp.slug}/", include(f"apps.{subapp.slug}.urls")))
urlpatterns.append(path("", include("apps.core.urls")))
```

Every sub-app `urls.py` sets `app_name`, which creates the namespace used by the
registry's `url_name` and by `{% url %}` in templates:

```python
# apps/weblocate/urls.py
app_name = "weblocate"
urlpatterns = [
    path("", IndexView.as_view(), name="index"),  # → "weblocate:index"
    path("export.pdf", export_pdf, name="pdf"),  # → "weblocate:pdf"
]
```

The URL prefix always matches the `SubApp.slug`. That keeps the nav's
active-link logic simple — `base.html` highlights a link when
`app.slug in current_path`.

---

## 5. Request flow

```
        Browser
          │  GET /weblocate/   (or POST a search)
          ▼
   ┌──────────────────────────────────────────────────────────┐
   │ Gunicorn → Django (config.wsgi:application)                │
   └──────────────────────────────────────────────────────────┘
          │
          ▼  MIDDLEWARE stack (config/settings/base.py)
   SecurityMiddleware → WhiteNoise → Sessions → Common
        → CSRF → Auth → Messages → XFrameOptions
          │
          │  (WhiteNoise short-circuits /static/* and serves the
          │   compiled, hashed asset directly — never reaches a view)
          ▼
   config/urls.py  ──prefix match──►  apps/weblocate/urls.py  (namespace "weblocate")
          │
          ▼
   IndexView (apps/weblocate/views.py)
     • on POST: resolve host → reject private/reserved IPs (SSRF guard)
       → call the geolocation API with HTTP_TIMEOUT → parse narrowly
     • degrades to "not configured" if keys are blank
          │
          ▼
   render("weblocate/index.html")  ── extends ──►  templates/base.html
          │                                              │
          │  context_processors.platform() injects:      │
          │     platform_name, nav_subapps, current_path │
          ▼                                              ▼
   HTML (shell + nav from the registry + app content)
          │  <link> assets/dist/app.css   (built by Tailwind, served by WhiteNoise)
          ▼
        Browser  ── pre-paint inline script sets data-theme to avoid a flash ──►  themed page
```

WebLocate stores the five most recent successful lookups in the Django session.
Each print link includes a random report ID so another tab can run a lookup
without changing the selected report. The plain `export.pdf` URL opens the
most recent successful lookup.

---

## 6. The adaptive design-token system

The UI is one hand-built design system compiled with **Tailwind CSS v4's
CSS-first pipeline**. Source: `assets/css/app.css`. Build: the
`@tailwindcss/cli` scripts in `package.json` emit `assets/dist/app.css`.

### How theming works

1. **Semantic tokens are CSS custom properties.** `:root` defines the light
   palette (`--bg`, `--surface`, `--text`, `--border`, `--primary`,
   `--brand`, `--accent`, shadows, …). A `[data-theme="dark"]` block redefines the
   same names with dark values.

2. **The theme is an attribute, not a media query.** `<html data-theme="…">`
   selects the active palette. An inline script in `base.html` sets it **before
   first paint** from `localStorage`, defaulting to light.
   `assets/js/theme.js` toggles it at runtime and persists the choice. A custom Tailwind variant keys `dark:` utilities off
   the same attribute:

   ```css
   @custom-variant dark (&:where([data-theme="dark"], [data-theme="dark"] *));
   ```

3. **`@theme inline` maps tokens onto utilities.** Because the mapping is
   `inline`, Tailwind utilities resolve to the live CSS variables at runtime —
   so `bg-surface`, `text-muted`, `border-border`, `rounded-card`,
   `font-display`, etc. automatically follow whichever theme is active. No
   duplicate light/dark class sets in the markup.

4. **Shared brand color.** Apps can still declare `SubApp.accent` metadata.
   Both tools share the [Meridian Blue palette](DESIGN.md).

5. **Components, not utility soup.** `app.css` also defines the reusable
   component classes the templates lean on — `.container-app`, `.card`,
   `.surface`, `.btn` (+ variants/sizes), `.input`, `.badge`, `.chip`, `.kv`,
   `.state`, `.skeleton`, `.query-box`, `.app-panel` and `.reveal`.

6. **Templates are the content source.** Tailwind scans the templates *and* the
   Python apps for class names, so class strings inside registry metadata are
   picked up too:

   ```css
   @source "../../templates";
   @source "../../apps";
   ```

   That's why **changing a template's classes or adding a sub-app means
   rebuilding the CSS** (`npm run build:css`, or keep `npm run watch:css`
   running).

Icons are inline SVG from `templates/components/icon.html` (`currentColor`,
accessible, never emoji), included as
`{% include "components/icon.html" with name="globe" class="size-5" %}`.

---

## 7. Static files & production hardening

### Static files (WhiteNoise)

WhiteNoise serves static assets straight from the app server — no separate web
server or CDN required.

- Django collects `assets/dist/`, `assets/img/` and `assets/js/` into
  `staticfiles/` with their existing URL prefixes. The source stylesheet in
  `assets/css/` uses a Tailwind import that only the Node build can resolve.
  Run `npm ci --ignore-scripts` and `npm run build:css` before `collectstatic`.
- **Prod:** `CompressedManifestStaticFilesStorage` — `collectstatic` produces
  hashed, compressed filenames for far-future caching.
- **Dev:** overridden to `CompressedStaticFilesStorage` with
  `WHITENOISE_USE_FINDERS` + `WHITENOISE_AUTOREFRESH`, so assets are served
  live from disk without a manifest or `collectstatic` step.
- `WhiteNoiseMiddleware` sits high in the stack (right after
  `SecurityMiddleware`) so static requests are answered before routing.

### Production security (`config/settings/prod.py`)

- **Fail-fast config:** raises `ImproperlyConfigured` if `SECRET_KEY` or
  `ALLOWED_HOSTS` is missing — the app refuses to start misconfigured.
- **HTTPS:** `SECURE_SSL_REDIRECT` (default on), and
  `SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")` so it trusts a
  TLS-terminating proxy.
- **HSTS:** 1-year `SECURE_HSTS_SECONDS`, `INCLUDE_SUBDOMAINS`, `PRELOAD`.
- **Cookies** use `SECURE_COOKIES=True` for sessions and CSRF tokens by default.
  Local Compose defaults to loopback HTTP and lets browsers send both cookies
  over that connection. Session cookies remain HTTP-only.
- **Misc:** `SECURE_CONTENT_TYPE_NOSNIFF`, `X_FRAME_OPTIONS = "DENY"`,
  `SECURE_REFERRER_POLICY = "same-origin"`, and env-driven
  `CSRF_TRUSTED_ORIGINS`.
- **Logging:** console handler at `INFO`; `django.request` at `ERROR`.

### Application-level defense

Independent of the framework settings, the sub-app views are written
defensively (see their module docstrings):

- every outbound `requests` call passes an explicit `HTTP_TIMEOUT`;
- failures are caught narrowly and surfaced as friendly messages, never 500s;
- WebLocate rejects private / reserved / loopback IPs before querying upstream
  (defense-in-depth against SSRF reconnaissance);
- missing API credentials degrade to a "not configured" state.

---

## 8. Extending the platform

The registry pattern is the extension point. A new sub-app is an ordinary Django
app under `apps/` that:

1. defines an `AppConfig` whose `ready()` calls `registry.register(SubApp(...))`,
2. is added to `SUBAPPS` in `config/settings/base.py`,
3. defines `apps/<slug>/urls.py` with an `app_name` for automatic routing,
4. ships templates that `{% extends "base.html" %}` and use the design tokens.

Then rebuild the CSS so Tailwind picks up the new templates' classes. The
`startsubapp` management command (`apps/core/management/commands/`) scaffolds
steps 1, 3 and 4. See [the complete guide](docs/adding-a-subapp.md).
