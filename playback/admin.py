from django.contrib import admin

from core.admin import BaseAdmin, duration_text

from .models import WatchProgress


@admin.register(WatchProgress)
class WatchProgressAdmin(BaseAdmin):
    list_display = ("profile", "video", "watched_until", "completed", "updated_at")
    list_filter = ("completed",)
    list_select_related = ("profile__user", "video")
    search_fields = ("profile__name", "profile__user__email", "video__title")
    readonly_fields = ("profile", "video", "watched_until", "completed")
    fields = ("active", "profile", "video", "watched_until", "completed")

    def has_add_permission(self, request):
        return False

    @admin.display(description="Watched until", ordering="position")
    def watched_until(self, progress):
        return duration_text(progress.position)
