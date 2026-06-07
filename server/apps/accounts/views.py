import uuid
from rest_framework import status, generics, permissions
from rest_framework.response import Response
from rest_framework.views import APIView
from .models import User
from .serializers import UserSerializer, UserRegistrationSerializer, APIKeySerializer


class RegisterView(generics.CreateAPIView):
    """Register a new user account."""
    queryset = User.objects.all()
    permission_classes = (permissions.AllowAny,)
    serializer_class = UserRegistrationSerializer

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        return Response(
            UserSerializer(user).data,
            status=status.HTTP_201_CREATED,
        )


class ProfileView(generics.RetrieveUpdateAPIView):
    """Get or update the authenticated user's profile."""
    serializer_class = UserSerializer

    def get_object(self):
        return self.request.user


class RegenerateAPIKeyView(APIView):
    """Regenerate the user's API key."""

    def post(self, request):
        user = request.user
        user.api_key = uuid.uuid4()
        user.save(update_fields=['api_key'])
        return Response(
            APIKeySerializer({
                'api_key': str(user.api_key),
                'message': 'API key regenerated successfully',
            }).data,
        )
