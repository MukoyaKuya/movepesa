from django.urls import path
from . import views

urlpatterns = [
    path('api-keys/', views.APIKeyListCreateView.as_view(), name='api-key-list'),
    path('api-keys/<int:pk>/', views.APIKeyDetailView.as_view(), name='api-key-detail'),
]
