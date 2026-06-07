from rest_framework.authentication import BaseAuthentication
from rest_framework.exceptions import AuthenticationFailed
from django.utils import timezone
from .models import APIKey


class APIKeyAuthentication(BaseAuthentication):
    """
    Authenticate requests using an API key.

    The key should be provided in the Authorization header as:
    Authorization: ApiKey <your-api-key>
    """

    def authenticate(self, request):
        auth_header = request.META.get('HTTP_AUTHORIZATION', '')

        if not auth_header.startswith('ApiKey '):
            return None

        api_key_value = auth_header.split(' ', 1)[1].strip()

        try:
            api_key = APIKey.objects.select_related('user').get(
                key=api_key_value,
                is_active=True,
            )
        except APIKey.DoesNotExist:
            raise AuthenticationFailed('Invalid or inactive API key.')

        # Check expiration
        if api_key.expires_at and api_key.expires_at < timezone.now():
            raise AuthenticationFailed('API key has expired.')

        # Update last used timestamp
        api_key.last_used_at = timezone.now()
        api_key.save(update_fields=['last_used_at'])

        return (api_key.user, api_key)
