# Adding a sub web app

This platform is designed so that adding a new tool is a **self-contained**
step. You never touch the home page, the navigation, or any central list of
cards — every sub-app describes itself to a registry, and the shell discovers it
from there. (For the why, see [ARCHITECTURE.md](../ARCHITECTURE.md) §3.)

This guide covers two paths:

- **[The fast path](#the-fast-path-startsubapp)** — scaffold with
  `manage.py startsubapp`.
- **[By hand](#by-hand)** — the same result, step by step, so you understand
  exactly what's generated.

Either way, the wiring you must end up with is identical:

> **The four things that make a sub-app real**
> 1. An `AppConfig.ready()` that calls `registry.register(SubApp(...))`.
> 2. The app added to `SUBAPPS` in `config/settings/base.py`.
> 3. A URL module at `apps/<slug>/urls.py` with an `app_name` and a named index route.
> 4. Templates that `{% extends "base.html" %}` and use the design tokens.
>
> Then **rebuild the CSS** so Tailwind sees the new templates' classes.

---

## The fast path: `startsubapp`

The `startsubapp` management command
(`apps/core/management/commands/startsubapp.py`) scaffolds a new sub-app: the
app package, an `AppConfig` whose `ready()` registers a pre-filled `SubApp`, a
`urls.py` with an `app_name`, a `views.py`, and a starter template that extends
`base.html`.

```bash
.venv/bin/python manage.py startsubapp shorten \
  --name "Shorten" \
  --tagline "Long links, made tiny" \
  --description "Turn an unwieldy URL into a short, shareable link." \
  --icon globe \
  --accent cyan \
  --category Tools \
  --order 30
```

**Arguments**

| Argument | Required | Meaning |
| --- | --- | --- |
| `slug` | yes | This determines the Django label, the app folder (`apps/<slug>/`) and the URL prefix (`/<slug>/`). Use a lowercase Python identifier that starts with a letter or underscore and is not a Python keyword. |
| `--name` | optional | Display name on the hub card and nav. Defaults to a title-cased slug. |
| `--tagline` | optional | One-line pitch under the name. Defaults to an editable placeholder. |
| `--description` | optional | Longer card blurb. Defaults to an editable placeholder. |
| `--icon` | optional | Icon key from `templates/components/icon.html` (e.g. `globe`, `film`, `server`, `map-pin`, `compass`, `ticket`). Validated against the available set. Default: `sparkles`. |
| `--accent` | optional | Accent color, one of `indigo, cyan, violet, emerald, amber, rose, blue, orange`. Validated. Default: `indigo`. |
| `--category` | optional | Category label used for the hub's grouping/filter chips. Default: `Tools`. |
| `--order` | optional | Sort order on the hub (lower sorts first). Default: `100`. |

Invalid `--icon`/`--accent` values, a non-identifier slug, or a slug that's
already taken all fail early with a clear message. On success the command prints
the files it created and a **NEXT STEPS** reminder. Finish the wiring it can't
safely do for you:

1. **Add the app to `SUBAPPS`** in `config/settings/base.py`:

   ```python
   SUBAPPS = [
       "apps.core",
       "apps.weblocate",
       "apps.similar",
       "apps.shorten",
   ]
   ```

   At startup, `config/urls.py` automatically mounts `apps.shorten.urls` at
   `/shorten/`. Adding a second route manually duplicates its namespace.

2. **Rebuild the CSS** so Tailwind picks up the new template's classes.

   ```bash
   npm run build:css        # or keep `npm run watch:css` running
   ```

3. **Start or restart Django.**

   ```bash
   .venv/bin/python manage.py runserver
   ```

Your app now appears on the hub and in the top navigation.

> Tip: open the generated `apps/<slug>/apps.py` and flesh out the `SubApp`'s
> `tagline`, `description`, `category`, `order`, and `tags` — those drive how the
> card reads and where it sorts on the hub (see
> [the SubApp fields](#the-subapp-fields)).

---

## By hand

Say you're adding a **Shorten** URL-shortener at `/shorten/`. Mirror the
existing apps (`apps/weblocate/`, `apps/similar/`).

### 1. Create the app package

```
apps/shorten/
├── __init__.py
├── apps.py
├── urls.py
├── views.py
└── (models.py, admin.py, tests.py as needed)
```

Create the destination folder before running Django's scaffolder.

```bash
mkdir -p apps/shorten
.venv/bin/python manage.py startapp shorten apps/shorten
```

### 2. Register the SubApp from `AppConfig.ready()`

This is the one step that makes the app appear on the hub and in the nav.

```python
# apps/shorten/apps.py
from django.apps import AppConfig


class ShortenConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.shorten"
    label = "shorten"
    verbose_name = "Shorten"

    def ready(self):
        from apps.core.registry import SubApp, registry

        registry.register(
            SubApp(
                slug="shorten",
                name="Shorten",
                tagline="Long links, made tiny",
                description=("Turn an unwieldy URL into a short, shareable link in one click."),
                url_name="shorten:index",
                icon="link",
                accent="emerald",
                category="Tools",
                order=30,
                tags=("links", "url", "share"),
            )
        )
```

> Import `registry` **inside** `ready()`, not at module top level — `ready()`
> runs after the app registry is populated, which keeps imports safe.

### 3. Add URLs with an `app_name`

```python
# apps/shorten/urls.py
from django.urls import path

from .views import IndexView

app_name = "shorten"

urlpatterns = [
    path("", IndexView.as_view(), name="index"),
]
```

The `app_name` creates the `shorten:` namespace that `SubApp.url_name`
(`"shorten:index"`) and `{% url 'shorten:index' %}` resolve against.

### 4. Write a view

Class-based views match the existing apps. Keep views **stateless** across
requests (no data on `self`). If you call an external API, read its config from
`settings`, always pass `timeout=settings.HTTP_TIMEOUT`, catch failures
narrowly, and degrade to a friendly state when keys are missing — see
`apps/weblocate/views.py` and `apps/similar/views.py` for the pattern.

```python
# apps/shorten/views.py
from django.views.generic import TemplateView


class IndexView(TemplateView):
    template_name = "shorten/index.html"
```

### 5. Add a template that extends the shell

```django
{# templates/shorten/index.html #}
{% extends "base.html" %}

{% block title %}Shorten · {{ platform_name }}{% endblock %}

{% block content %}
<section class="container-app py-12" data-accent="emerald">
  <header class="max-w-xl">
    <span class="badge badge-accent">
      {% include "components/icon.html" with name="link" class="size-3.5" %}
      Tools
    </span>
    <h1 class="mt-4 font-display text-3xl font-bold text-text">Shorten</h1>
    <p class="mt-2 text-muted">Long links, made tiny.</p>
  </header>

  <form method="post" class="search mt-6 max-w-xl">
    {% csrf_token %}
    <div class="search-field">
      {% include "components/icon.html" with name="link" class="size-5" %}
      <label for="url" class="sr-only">URL to shorten</label>
      <input id="url" name="url" type="url" class="input"
             placeholder="https://example.com/very/long/link" required>
    </div>
    <button type="submit" class="btn btn-accent">Shorten</button>
  </form>
</section>
{% endblock %}
```

Use the design system (see [CLAUDE.md / the design contract](../README.md#tech-stack)):
component classes (`.card`, `.btn`, `.input`, `.badge`, `.kv`, `.state`),
semantic tokens (`text-text`, `text-muted`, `border-border`, `bg-surface`), the
inline icon include (never emoji), a `<label>` for every input, `{% csrf_token %}`
in POST forms, and `target="_blank" rel="noopener"` on external links.

### 6. Register the app in settings

```python
# config/settings/base.py
SUBAPPS = [
    "apps.core",
    "apps.weblocate",
    "apps.similar",
    "apps.shorten",  # ← add — so Django loads it and runs ready()
]
```

The root URL configuration uses the registered slug to import
`apps.shorten.urls` and serve it at `/shorten/`.

### 7. Rebuild the CSS and run

```bash
npm run build:css
.venv/bin/python manage.py runserver
```

Visit <http://127.0.0.1:8000/> — the **Shorten** card is on the hub, and
**Shorten** is in the nav. No hub/nav code was edited.

---

## The `SubApp` fields

Defined in `apps/core/registry.py`. The dataclass is **frozen** (immutable once
created).

| Field | Type | Default | What it controls |
| --- | --- | --- | --- |
| `slug` | `str` | — (required) | Unique app folder name and URL prefix. Registering a duplicate slug raises `ValueError`. |
| `name` | `str` | — (required) | Display name: hub card title and nav link text. |
| `tagline` | `str` | — (required) | One-line summary included in hub searches. |
| `description` | `str` | — (required) | Longer blurb on the hub card. |
| `url_name` | `str` | — (required) | Reversible route for the card/nav link, e.g. `"shorten:index"`. Must match the app's `app_name` + a URL `name`. |
| `icon` | `str` | `"sparkles"` | Icon key from `templates/components/icon.html`. |
| `accent` | `str` | `"indigo"` | Accent metadata. The current stylesheet maps every `data-accent` value to the shared brand color. |
| `category` | `str` | `"Tools"` | Groups the app; powers the hub's filter chips. |
| `order` | `int` | `100` | Sort order on the hub (lower = earlier). Existing apps use 10, 20. |
| `enabled` | `bool` | `True` | Set `False` to hide from the hub and nav without deleting the app. |
| `tags` | `tuple[str, ...]` | `()` | Searchable keywords; the first three render as small badges on the card, and all of them feed the hub's live search box. |

### How it appears on the hub

`templates/core/home.html` loops over the enabled apps and renders, per card:

- the `icon` and a `category` badge
- the `name` and `description`
- up to three `tags` and an Open link to `url_name`

The distinct `category` values become the **filter chips** at the top of the
hub, and `name` + `tagline` + `tags` are what the hub's **search box** matches
against. Cards are ordered by `(order, name)`.

---

## Checklist

- [ ] App package under `apps/<slug>/` with an `AppConfig`.
- [ ] `ready()` calls `registry.register(SubApp(...))` (import `registry` inside `ready()`).
- [ ] `urls.py` sets `app_name` and defines the route named in `url_name`.
- [ ] App added to `SUBAPPS` in `config/settings/base.py`.
- [ ] The app loads at its automatically registered `/<slug>/` URL.
- [ ] Template `{% extends "base.html" %}`, uses tokens/components, labels + CSRF + `rel="noopener"`.
- [ ] If it calls an external API: read config from `settings`, pass `timeout=settings.HTTP_TIMEOUT`, catch narrowly, degrade gracefully.
- [ ] **Rebuilt the CSS** (`npm run build:css`).
- [ ] Verified the card on the hub and the link in the nav.
