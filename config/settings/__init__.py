"""Environment-aware settings loader.

Read ``DJANGO_ENV`` from the process environment or .env, defaulting to dev.
Keep ``DJANGO_SETTINGS_MODULE`` set to ``config.settings`` in both environments.
"""

from decouple import config

_env = config("DJANGO_ENV", default="dev").strip().lower()

if _env in ("prod", "production"):
    from .prod import *  # noqa: F401,F403
else:
    from .dev import *  # noqa: F401,F403
