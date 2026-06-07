import secrets
from rest_framework import status, generics, permissions
from rest_framework.response import Response

from .models import APIKey
from .serializers import APIKeySerializer, APIKeyCreateSerializer


class APIKeyListCreateView(generics.ListCreateAPIView):
    """List all API keys or create a new one."""

    def get_serializer_class(self):
        if self.request.method == 'POST':
            return APIKeyCreateSerializer
        return APIKeySerializer

    def get_queryset(self):
        return APIKey.objects.filter(user=self.request.user)

    def perform_create(self, serializer):
        # Generate a secure random key
        key = 'lipia_' + secrets.token_hex(32)
        serializer.save(user=self.request.user, key=key)

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        self.perform_create(serializer)
        # Return full key only on creation
        return Response(
            APIKeySerializer(serializer.instance).data,
            status=status.HTTP_201_CREATED,
        )


class APIKeyDetailView(generics.RetrieveUpdateDestroyAPIView):
    """Get, update, or delete a specific API key."""

    serializer_class = APIKeySerializer

    def get_queryset(self):
        return APIKey.objects.filter(user=self.request.user)
