"""Development settings.

Loaded by default in manage.py. Never use these settings in production.
"""

from config.settings.base import *  # noqa: F403
from config.settings.base import BASE_DIR, get_env_bool, get_env_list

# Allow an explicit local-only key when .env is not yet configured.
# Production strictly requires DJANGO_SECRET_KEY via require_env().
SECRET_KEY = SECRET_KEY or "dev-only-insecure-key-do-not-use-in-prod"  # noqa: F405

DEBUG = get_env_bool("DJANGO_DEBUG", default=True)

ALLOWED_HOSTS = get_env_list("DJANGO_ALLOWED_HOSTS", default=["localhost", "127.0.0.1"])

# Dev-only opt-in fallback when PostgreSQL/Docker is unavailable locally.
# Never enabled in prod.py.
if get_env_bool("USE_SQLITE_FOR_DEV", default=False):
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "db.sqlite3",
        }
    }

EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"
