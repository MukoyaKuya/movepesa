from rest_framework import serializers
from .models import APIKey


class APIKeySerializer(serializers.ModelSerializer):
    """Serialize API key data. Key value is only shown on creation."""

    key = serializers.CharField(read_only=True)

    class Meta:
        model = APIKey
        fields = ('id', 'name', 'key', 'is_active', 'last_used_at', 'created_at', 'expires_at')
        read_only_fields = ('id', 'key', 'last_used_at', 'created_at')


class APIKeyCreateSerializer(serializers.ModelSerializer):
    """Serializer for creating a new API key (shows key value once)."""

    class Meta:
        model = APIKey
        fields = ('name', 'expires_at')
