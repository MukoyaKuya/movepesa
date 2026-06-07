from rest_framework import serializers
from .models import User


class UserSerializer(serializers.ModelSerializer):
    """Serialize user data (excluding sensitive fields)."""

    class Meta:
        model = User
        fields = (
            'id', 'email', 'username', 'company_name', 'phone_number',
            'api_key', 'is_verified', 'monthly_transaction_limit',
            'created_at', 'updated_at',
        )
        read_only_fields = ('id', 'api_key', 'is_verified', 'created_at', 'updated_at')


class UserRegistrationSerializer(serializers.ModelSerializer):
    """Serializer for user registration."""

    password = serializers.CharField(write_only=True, min_length=8)

    class Meta:
        model = User
        fields = ('email', 'username', 'password', 'company_name', 'phone_number')

    def create(self, validated_data):
        user = User.objects.create_user(
            email=validated_data.get('email'),
            username=validated_data.get('username'),
            password=validated_data['password'],
            company_name=validated_data.get('company_name', ''),
            phone_number=validated_data.get('phone_number', ''),
        )
        return user


class APIKeySerializer(serializers.Serializer):
    """Serializer for API key response."""
    api_key = serializers.CharField(read_only=True)
    message = serializers.CharField(read_only=True)
