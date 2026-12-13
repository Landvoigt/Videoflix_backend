from django.contrib import admin

from core.admin import BaseAdmin

from video.models import Episode

from .models import Series


class EpisodeInline(admin.TabularInline):
    model = Episode
    extra = 0
    can_delete = False
    show_change_link = True
    fields = ("season_number", "episode_number", "title", "status", "duration", "active")
    readonly_fields = fields
    ordering = ("season_number", "episode_number")

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Series)
class SeriesAdmin(BaseAdmin):
    list_display = ("title", "private", "age_rating", "release_year", "created_at")
    list_filter = ("private", "categories", "age_rating")
    search_fields = ("title", "key")
    readonly_fields = ("key",)
    fieldsets = (
        (None, {"fields": ("title", "description", "categories", "age_rating", "release_year", "thumbnail", "key")}),
        ("Access", {
            "fields": ("private", "users", "groups"),
            "description": "Private: only the users and groups below (and staff) can see it. Public: everybody.",
        }),
    )
    filter_horizontal = ("categories", "groups")
    autocomplete_fields = ("users",)
    inlines = [EpisodeInline]
