from django.contrib import admin
from .models import User, APIKeyUsage


@admin.register(User)
class UserAdmin(admin.ModelAdmin):
    list_display = ('email', 'username', 'company_name', 'is_verified', 'monthly_transaction_limit', 'created_at')
    search_fields = ('email', 'username', 'company_name')
    list_filter = ('is_verified', 'is_active')


@admin.register(APIKeyUsage)
class APIKeyUsageAdmin(admin.ModelAdmin):
    list_display = ('user', 'endpoint', 'method', 'status_code', 'timestamp')
    search_fields = ('user__email', 'endpoint')
    list_filter = ('method', 'status_code', 'timestamp')
