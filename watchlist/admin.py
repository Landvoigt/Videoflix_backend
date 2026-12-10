from django.contrib import admin

from core.admin import BaseAdmin

from .models import WatchlistEntry


@admin.register(WatchlistEntry)
class WatchlistEntryAdmin(BaseAdmin):
    list_display = ("profile", "video", "created_at")
    list_select_related = ("profile__user", "video")
    search_fields = ("profile__name", "profile__user__email", "video__title")
    autocomplete_fields = ("profile", "video")
