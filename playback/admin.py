from django.contrib import admin

from core.admin import BaseAdmin

from .models import WatchProgress


@admin.register(WatchProgress)
class WatchProgressAdmin(BaseAdmin):
    list_display = ("profile", "video", "position", "completed", "updated_at")
    list_filter = ("completed",)
    list_select_related = ("profile__user", "video")
    search_fields = ("profile__name", "profile__user__email", "video__title")
    readonly_fields = ("profile", "video", "position", "completed")

    def has_add_permission(self, request):
        return False
