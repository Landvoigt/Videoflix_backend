from django.contrib import admin

from core.admin import BaseAdmin

from .models import Profile


@admin.register(Profile)
class ProfileAdmin(BaseAdmin):
    list_display = ("name", "user", "avatar_id", "language", "created_at")
    list_select_related = ("user",)
    search_fields = ("name", "user__email")
    autocomplete_fields = ("user",)
