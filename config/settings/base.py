"""
Base settings shared by every environment.

Environment-specific overrides live in ``dev.py`` / ``prod.py`` and are selected
by ``config/settings/__init__.py`` via the ``DJANGO_ENV`` variable. No secrets
or environment assumptions belong in this file.
"""

from pathlib import Path

from decouple import Csv, config

# config/settings/base.py -> config/settings -> config -> <project root>
BASE_DIR = Path(__file__).resolve().parent.parent.parent

# --- Identity -------------------------------------------------------------
PLATFORM_NAME = config("PLATFORM_NAME", default="Mazhar · Apps")
PLATFORM_TAGLINE = config(
    "PLATFORM_TAGLINE",
    default="A growing collection of small, useful web apps.",
)

# --- Core security --------------------------------------------------------
# Required in production (see prod.py); dev.py supplies an insecure fallback.
SECRET_KEY = config("SECRET_KEY", default="")
DEBUG = config("DEBUG", default=False, cast=bool)
ALLOWED_HOSTS = [host for host in config("ALLOWED_HOSTS", default="", cast=Csv()) if host]

# --- Applications ---------------------------------------------------------
DJANGO_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
]

# Platform sub-apps. To add a new sub web app: create it under apps/, register
# a SubApp in its AppConfig.ready(), and add it here (or use `startsubapp`).
SUBAPPS = [
    "apps.core",
    "apps.weblocate",
    "apps.similar",
]

INSTALLED_APPS = DJANGO_APPS + SUBAPPS

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    # WhiteNoise serves hashed static assets straight from the app server.
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "apps.core.context_processors.platform",
            ],
        },
    },
]

# --- Database -------------------------------------------------------------
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        # DB_PATH lets containers point at a mounted volume so data survives.
        "NAME": config("DB_PATH", default=str(BASE_DIR / "db.sqlite3")),
    }
}

# --- Auth -----------------------------------------------------------------
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# --- I18N -----------------------------------------------------------------
LANGUAGE_CODE = "en-us"
TIME_ZONE = config("TIME_ZONE", default="Asia/Dhaka")
USE_I18N = True
USE_TZ = True

# --- Static files (WhiteNoise) -------------------------------------------
STATIC_URL = "/static/"
# Keep the public URL prefixes while excluding assets/css/app.css. Its
# @import "tailwindcss" is build input that manifest storage cannot resolve.
STATICFILES_DIRS = [(name, BASE_DIR / "assets" / name) for name in ("dist", "img", "js")]
STATIC_ROOT = BASE_DIR / "staticfiles"
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"},
}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# --- Outbound HTTP --------------------------------------------------------
# Every external API call must pass a timeout; this is the shared default.
HTTP_TIMEOUT = config("HTTP_TIMEOUT", default=8, cast=int)

# --- Per sub-app service config ------------------------------------------
# Leaving a URL/key blank makes the sub-app render a friendly "not configured"
# state instead of crashing — handy for local dev and public demos.
WEBLOCATE = {
    "LOCAL_SELF_LOOKUP": config("WEBLOCATE_LOCAL_SELF_LOOKUP", default=False, cast=bool),
    "IP_API_URL": config("WEBLOCATE_IP_API_URL", default=""),
    "IP_API_KEY": config("WEBLOCATE_IP_API_KEY", default=""),
    "GEOCODE_API_URL": config("WEBLOCATE_GEOCODE_API_URL", default=""),
    "GEOCODE_API_KEY": config("WEBLOCATE_GEOCODE_API_KEY", default=""),
}
SIMILAR_USE_THREADS = config("SIMILAR_USE_THREADS", default=True, cast=bool)
SIMILAR = {
    "TASTE_API_URL": config("SIMILAR_TASTE_API_URL", default=""),
    "TASTE_API_KEY": config("SIMILAR_TASTE_API_KEY", default=""),
    "OMDB_API_URL": config("SIMILAR_OMDB_API_URL", default=""),
    "OMDB_API_KEY": config("SIMILAR_OMDB_API_KEY", default=""),
}
