"""Production settings.

Fails fast if critical secrets or host restrictions are missing.
"""

from config.settings.base import *  # noqa: F403
from config.settings.base import get_env_list, require_env

DEBUG = False

SECRET_KEY = require_env("DJANGO_SECRET_KEY")

ALLOWED_HOSTS = get_env_list("DJANGO_ALLOWED_HOSTS")
if not ALLOWED_HOSTS:
    raise ValueError("DJANGO_ALLOWED_HOSTS must be set in production.")

# Ensure PostgreSQL credentials are explicitly supplied in production.
DATABASES["default"]["NAME"] = require_env("POSTGRES_DB")  # noqa: F405
DATABASES["default"]["USER"] = require_env("POSTGRES_USER")  # noqa: F405
DATABASES["default"]["PASSWORD"] = require_env("POSTGRES_PASSWORD")  # noqa: F405
DATABASES["default"]["HOST"] = require_env("POSTGRES_HOST")  # noqa: F405

# HTTPS and cookie hardening
SESSION_COOKIE_SECURE = True
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SECURE = True
CSRF_COOKIE_HTTPONLY = True
CSRF_COOKIE_SAMESITE = "Lax"
SECURE_SSL_REDIRECT = True
SECURE_HSTS_SECONDS = 31536000
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_HSTS_PRELOAD = True
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = "DENY"
