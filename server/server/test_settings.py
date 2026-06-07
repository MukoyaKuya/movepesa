"""
Test settings for Lipia Online.

Overrides the database to use SQLite in-memory so tests run
without a running PostgreSQL instance.
"""

from .settings import *  # noqa: F403

# Use SQLite in-memory for fast, portable tests.
# Merge with the existing DATABASES dict to preserve keys Django's request
# handler needs during testing (ATOMIC_REQUESTS, CONN_MAX_AGE, etc.).
DATABASES['default'] = {
    **DATABASES['default'],
    'ENGINE': 'django.db.backends.sqlite3',
    'NAME': ':memory:',
}

# dj_rest_auth.registration requires allauth.socialaccount to be imported
# when URL configs are resolved. Add it here for the test runner.
INSTALLED_APPS = list(INSTALLED_APPS) + ['allauth.socialaccount']  # noqa: F405
