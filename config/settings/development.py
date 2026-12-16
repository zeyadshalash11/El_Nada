"""
Development settings for nada_erp.
"""

from .base import *  # noqa: F401, F403

DEBUG = True

# Disable WhiteNoise manifest strictness in local development
STORAGES["staticfiles"] = {
    "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage",
}

# Email backend for development
EMAIL_BACKEND = 'django.core.mail.backends.console.EmailBackend'
