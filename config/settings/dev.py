"""Development settings — convenient and forgiving, never for production."""

from .base import *  # noqa: F401,F403

DEBUG = True
ALLOWED_HOSTS = ["*"]
INTERNAL_IPS = ["127.0.0.1"]

# Convenience for local dev / CI when no .env is present. Never used in prod.
if not SECRET_KEY:  # noqa: F405
    SECRET_KEY = "django-insecure-dev-only-do-not-use-in-production"  # noqa: S105

EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"

# Serve assets straight from disk in dev (no manifest / collectstatic needed).
STORAGES["staticfiles"]["BACKEND"] = (  # noqa: F405
    "whitenoise.storage.CompressedStaticFilesStorage"
)
WHITENOISE_USE_FINDERS = True
WHITENOISE_AUTOREFRESH = True
