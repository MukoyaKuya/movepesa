"""
Pytest configuration and fixtures for the payments app.

Provides a DarajaAPI instance with overridden settings so tests
don't need real Safaricom credentials. HTTP calls are mocked
using the `responses` library at the test function level.

The test database uses SQLite in-memory so tests don't require
a running PostgreSQL instance.
"""

import pytest
from django.test.utils import override_settings

from apps.payments.daraja import DarajaAPI


def pytest_configure():
    """Override database to use SQLite in-memory for fast offline tests."""
    from django.conf import settings

    settings.DATABASES['default'] = {
        **settings.DATABASES['default'],
        'ENGINE': 'django.db.backends.sqlite3',
        'NAME': ':memory:',
    }


@pytest.fixture
def daraja_settings():
    """Apply minimal Daraja settings for testing."""
    return override_settings(
        DARAJA_CONSUMER_KEY='test_consumer_key',
        DARAJA_CONSUMER_SECRET='test_consumer_secret',
        DARAJA_PASSKEY='test_passkey',
        DARAJA_SHORTCODE='174379',
        DARAJA_CALLBACK_URL='https://example.com/api/daraja/callback/',
        DARAJA_ENVIRONMENT='sandbox',
    )


@pytest.fixture
def api(daraja_settings):
    """Provide a configured DarajaAPI instance with test settings."""
    with daraja_settings:
        yield DarajaAPI()


@pytest.fixture
def api_production(daraja_settings):
    """Provide a DarajaAPI instance configured for production."""
    with override_settings(DARAJA_ENVIRONMENT='production'):
        yield DarajaAPI()
