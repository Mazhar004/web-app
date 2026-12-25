"""``startsubapp`` — scaffold a new, fully wired sub web app in one command.

This is the key DX feature that lets the platform scale: instead of hand-writing
an ``AppConfig``, ``urls.py``, a view, a registry entry and a template every time,
a contributor runs::

    python manage.py startsubapp wordcount \
        --name "Word Count" \
        --tagline "Count words in a flash" \
        --description "Paste any text and get an instant word, character and line count." \
        --icon sparkles --accent violet --category Tools --order 40

…and gets a sub-app that auto-appears on the home hub once it is added to
``SUBAPPS`` and the CSS is rebuilt.

The generated app mirrors the conventions of ``apps/weblocate`` exactly:

* an ``AppConfig`` that registers a :class:`~apps.core.registry.SubApp` from
  ``ready()`` (so the hub auto-discovers it — no central card/route list);
* ``app_name`` + an ``index`` route;
* a ``TemplateView`` index view;
* a template that extends ``base.html``, scopes itself with ``data-accent`` and
  uses the existing design system (no hardcoded colors).
"""

from __future__ import annotations

import json
import keyword
import re
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

# Mirrors the accents documented for ``data-accent`` in the design system.
VALID_ACCENTS = (
    "cyan",
    "violet",
    "emerald",
    "amber",
    "rose",
    "blue",
    "indigo",
    "orange",
)

# The icon names available via ``templates/components/icon.html``.
VALID_ICONS = (
    "globe",
    "film",
    "sparkles",
    "search",
    "sun",
    "moon",
    "arrow-right",
    "arrow-up-right",
    "external",
    "map-pin",
    "clock",
    "building",
    "server",
    "star",
    "ticket",
    "info",
    "alert",
    "check",
    "x",
    "compass",
    "layers",
    "github",
    "mail",
    "link",
    "plus",
    "download",
)

# Free-text args must not carry control characters / newlines (which would turn
# the generated apps.py into a SyntaxError) or Django template syntax (which
# would inject stray {% %} / {{ }} tags into the generated index.html).
_BAD_TOKENS_MSG = "control characters, newlines, or Django template syntax ({% %} or {{ }})"
_FORBIDDEN_FREE_TEXT = re.compile(r"[\x00-\x1f]|\{\{|\}\}|\{%|%\}")


def _validate_free_text(field: str, value: str) -> None:
    if _FORBIDDEN_FREE_TEXT.search(value):
        raise CommandError(f"--{field} may not contain {_BAD_TOKENS_MSG}. Got: {value!r}")


def _py_literal(value: str) -> str:
    """Render a value as a safe, double-quoted Python string literal.

    JSON string syntax is a subset of Python's, so json.dumps yields a valid
    literal while correctly escaping quotes, backslashes and control chars.
    """
    return json.dumps(value, ensure_ascii=False)


# --------------------------------------------------------------------------- #
# File templates                                                              #
# --------------------------------------------------------------------------- #

APPS_PY = """\
from django.apps import AppConfig


class {class_name}Config(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.{slug}"
    label = "{slug}"
    verbose_name = {name}

    def ready(self):
        from apps.core.registry import SubApp, registry

        registry.register(
            SubApp(
                slug="{slug}",
                name={name},
                tagline={tagline},
                description={description},
                url_name="{slug}:index",
                icon="{icon}",
                accent="{accent}",
                category={category},
                order={order},
                tags=(),
            )
        )
"""

URLS_PY = """\
from django.urls import path

from .views import IndexView

app_name = "{slug}"

urlpatterns = [
    path("", IndexView.as_view(), name="index"),
]
"""

VIEWS_PY = """\
from django.views.generic import TemplateView


class IndexView(TemplateView):
    template_name = "{slug}/index.html"
"""

ADMIN_PY = """\
from django.contrib import admin  # noqa: F401

# Register your models here.
"""

MODELS_PY = """\
from django.db import models  # noqa: F401

# Create your models here.
"""

TESTS_PY = """\
from django.test import TestCase
from django.urls import reverse


class {class_name}IndexTests(TestCase):
    def test_index_renders(self):
        response = self.client.get(reverse("{slug}:index"))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "{slug}/index.html")
"""

# Starter template — mirrors the hero language of templates/core/home.html so a
# brand-new sub-app already looks premium and on-brand in both themes. Built
# entirely from semantic tokens + design-system component classes.
TEMPLATE_HTML = """\
{{% extends "base.html" %}}
{{% load static %}}

{{% block title %}}{name} — {tagline}{{% endblock %}}

{{% block content %}}
<div data-accent="{accent}">
  <section class="relative overflow-hidden">
    <div class="absolute inset-0 bg-grid [mask-image:radial-gradient(80%_60%_at_50%_0%,#000,transparent)]" aria-hidden="true"></div>
    <div class="absolute -top-40 left-1/2 -translate-x-1/2 w-[42rem] h-[42rem] rounded-full opacity-[0.15] blur-3xl pointer-events-none"
         style="background: radial-gradient(circle, var(--accent), transparent 60%);" aria-hidden="true"></div>

    <div class="container-app relative pt-16 pb-10 md:pt-24 md:pb-16 text-center">
      <span class="badge badge-accent reveal">
        {{% include "components/icon.html" with name="{icon}" class="size-3.5" %}}
        {category}
      </span>
      <h1 class="reveal delay-1 mt-5 font-display font-bold tracking-tight text-text text-4xl sm:text-5xl md:text-6xl">
        {name}
      </h1>
      <p class="reveal delay-2 mt-4 mx-auto max-w-xl text-base md:text-lg text-muted">
        {description}
      </p>

      <div class="reveal delay-3 mt-8 flex flex-wrap items-center justify-center gap-3">
        <a href="#start" class="btn btn-accent btn-lg">
          Get started {{% include "components/icon.html" with name="arrow-right" class="size-4" %}}
        </a>
        <a href="{{% url 'core:home' %}}" class="btn btn-ghost btn-lg">
          {{% include "components/icon.html" with name="layers" class="size-4" %}} All apps
        </a>
      </div>
    </div>
  </section>

  <section id="start" class="container-app pb-16">
    <div class="card glow-accent reveal p-6 md:p-8 max-w-2xl mx-auto text-center">
      <span class="grid place-items-center size-12 rounded-2xl mx-auto text-on-primary" style="background: var(--accent);">
        {{% include "components/icon.html" with name="{icon}" class="size-6" %}}
      </span>
      <h2 class="mt-4 font-display text-2xl font-semibold text-text">Start building {name}</h2>
      <p class="mt-2 text-sm md:text-base text-muted leading-relaxed">
        This is your starter page. Edit
        <span class="font-mono text-text">templates/{slug}/index.html</span> to build the UI and
        <span class="font-mono text-text">apps/{slug}/views.py</span> to add behavior — the design
        system (cards, buttons, inputs, badges) is ready to use.
      </p>
    </div>
  </section>
</div>
{{% endblock %}}
"""


class Command(BaseCommand):
    help = (
        "Scaffold a new, fully wired sub web app: AppConfig (auto-registered "
        "into the hub), urls, a TemplateView and a starter template that uses "
        "the design system. Run, then add 'apps.<slug>' to SUBAPPS and rebuild CSS."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "slug",
            help=(
                "URL-safe slug and Django app label, e.g. 'wordcount'. Must be a "
                "valid Python identifier (letters, digits, underscores; no leading digit)."
            ),
        )
        parser.add_argument(
            "--name",
            default=None,
            help="Human-readable display name shown on the hub card. Defaults to a title-cased slug.",
        )
        parser.add_argument(
            "--tagline",
            default=None,
            help="Short one-line pitch shown under the name. Defaults to a placeholder you can edit.",
        )
        parser.add_argument(
            "--description",
            default=None,
            help="Longer sentence describing what the app does. Defaults to a placeholder you can edit.",
        )
        parser.add_argument(
            "--icon",
            default="sparkles",
            help=(
                "Icon name from components/icon.html (e.g. globe, film, server, "
                "compass). Default: sparkles."
            ),
        )
        parser.add_argument(
            "--accent",
            default="indigo",
            help=(
                "Design-token accent used to re-skin the app: "
                + ", ".join(VALID_ACCENTS)
                + ". Default: indigo."
            ),
        )
        parser.add_argument(
            "--category",
            default="Tools",
            help="Category label used for grouping/filtering on the hub. Default: Tools.",
        )
        parser.add_argument(
            "--order",
            type=int,
            default=100,
            help="Sort order on the hub (lower sorts first). Default: 100.",
        )

    def handle(self, *args, **options):
        slug = options["slug"]

        # --- validate slug ------------------------------------------------- #
        if not slug.isidentifier():
            raise CommandError(
                f"'{slug}' is not a valid app slug. Use letters, digits and "
                "underscores only, and don't start with a digit (e.g. 'wordcount')."
            )
        if keyword.iskeyword(slug):
            raise CommandError(f"'{slug}' is a Python keyword and can't be used as an app slug.")
        if slug != slug.lower():
            raise CommandError(f"App slug must be lowercase; try '{slug.lower()}'.")

        # --- validate choices (clear, early failure) ----------------------- #
        accent = options["accent"]
        if accent not in VALID_ACCENTS:
            raise CommandError(
                f"Unknown accent '{accent}'. Choose one of: {', '.join(VALID_ACCENTS)}."
            )
        icon = options["icon"]
        if icon not in VALID_ICONS:
            raise CommandError(f"Unknown icon '{icon}'. Choose one of: {', '.join(VALID_ICONS)}.")

        name = options["name"] or slug.replace("_", " ").title()
        tagline = options["tagline"] or "A new sub-app — edit this tagline"
        description = (
            options["description"]
            or f"{name} is a brand-new sub web app. Replace this description with what it does."
        )
        category = options["category"]
        order = options["order"]
        class_name = "".join(part.capitalize() for part in slug.split("_")) or slug.capitalize()

        # Reject free-text values that would corrupt the generated files.
        for _field, _value in (
            ("name", name),
            ("tagline", tagline),
            ("description", description),
            ("category", category),
        ):
            _validate_free_text(_field, _value)

        # --- resolve paths ------------------------------------------------- #
        base_dir = Path(settings.BASE_DIR)
        app_dir = base_dir / "apps" / slug
        template_dir = base_dir / "templates" / slug

        if app_dir.exists():
            raise CommandError(
                f"apps/{slug} already exists at {app_dir}. Choose a different slug or "
                "remove the existing directory first."
            )

        # --- write app package -------------------------------------------- #
        migrations_dir = app_dir / "migrations"
        migrations_dir.mkdir(parents=True)

        files = {
            app_dir / "__init__.py": "",
            migrations_dir / "__init__.py": "",
            app_dir / "apps.py": APPS_PY.format(
                class_name=class_name,
                slug=slug,
                name=_py_literal(name),
                tagline=_py_literal(tagline),
                description=_py_literal(description),
                icon=icon,
                accent=accent,
                category=_py_literal(category),
                order=order,
            ),
            app_dir / "models.py": MODELS_PY,
            app_dir / "admin.py": ADMIN_PY,
            app_dir / "tests.py": TESTS_PY.format(class_name=class_name, slug=slug),
            app_dir / "urls.py": URLS_PY.format(slug=slug),
            app_dir / "views.py": VIEWS_PY.format(slug=slug),
        }
        for path, content in files.items():
            path.write_text(content, encoding="utf-8")

        # --- write template ------------------------------------------------ #
        template_dir.mkdir(parents=True, exist_ok=True)
        template_path = template_dir / "index.html"
        template_path.write_text(
            TEMPLATE_HTML.format(
                name=name,
                slug=slug,
                tagline=tagline,
                description=description,
                icon=icon,
                accent=accent,
                category=category,
            ),
            encoding="utf-8",
        )

        # --- report -------------------------------------------------------- #
        created = sorted(list(files.keys()) + [template_path])
        self.stdout.write(self.style.SUCCESS(f"Created sub-app '{slug}' ({name}):"))
        for path in created:
            self.stdout.write(f"  {path.relative_to(base_dir)}")

        self.stdout.write("")
        self.stdout.write(self.style.MIGRATE_HEADING("NEXT STEPS"))
        self.stdout.write(f'  1. Add "apps.{slug}" to SUBAPPS in config/settings/base.py')
        self.stdout.write("  2. Build the CSS:        npm run build:css")
        self.stdout.write("  3. Restart the dev server.")
        self.stdout.write(
            self.style.HTTP_INFO(
                f"  '{name}' then auto-mounts at /{slug}/ and appears on the hub — "
                "config/urls.py routes every registered sub-app automatically."
            )
        )
