"""Development settings — convenient and forgiving, never for production."""

from django.core.management.utils import get_random_secret_key

from .base import *  # noqa: F401,F403

DEBUG = True
ALLOWED_HOSTS = ["*"]
INTERNAL_IPS = ["127.0.0.1"]

# Set SECRET_KEY in .env to preserve signed sessions across restarts.
if not SECRET_KEY.strip():  # noqa: F405
    SECRET_KEY = get_random_secret_key()

MAILERS = {"default": {"BACKEND": "django.core.mail.backends.console.EmailBackend"}}

# Serve assets straight from disk in dev (no manifest / collectstatic needed).
STORAGES["staticfiles"]["BACKEND"] = (  # noqa: F405
    "whitenoise.storage.CompressedStaticFilesStorage"
)
WHITENOISE_USE_FINDERS = True
WHITENOISE_AUTOREFRESH = True
