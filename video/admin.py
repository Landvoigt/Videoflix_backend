from django.contrib import admin, messages

from core.admin import BaseAdmin

from .models import Episode, Film, Video
from .signals import enqueue_conversion


CONVERSION_FIELDS = ("key", "status", "thumbnail_generated", "duration", "max_resolution")


class BaseVideoAdmin(BaseAdmin):
    search_fields = ("title", "key")
    readonly_fields = CONVERSION_FIELDS
    actions = ["convert_again"]

    @admin.action(description="Convert selected failed or stuck videos again")
    def convert_again(self, request, queryset):
        retryable = [Video.Status.FAILED, Video.Status.PROCESSING]
        videos = list(queryset.filter(status__in=retryable).exclude(source_file=""))
        for video in videos:
            Video.objects.filter(pk=video.pk).update(status=Video.Status.PENDING)
            enqueue_conversion(video.pk)
        self.message_user(request, f"{len(videos)} video(s) queued for conversion.", messages.SUCCESS)


@admin.register(Film)
class FilmAdmin(BaseVideoAdmin):
    list_display = ("title", "status", "private", "age_rating", "release_year", "duration", "max_resolution", "created_at")
    list_filter = ("status", "private", "categories", "age_rating")
    fieldsets = (
        (None, {"fields": ("title", "description", "categories", "age_rating", "release_year", "source_file", "thumbnail")}),
        ("Access", {
            "fields": ("private", "users", "groups"),
            "description": "Private: only the users and groups below (and staff) can see it. Public: everybody.",
        }),
        ("Conversion", {"fields": CONVERSION_FIELDS}),
    )
    filter_horizontal = ("categories", "groups")
    autocomplete_fields = ("users",)

    def get_queryset(self, request):
        return super().get_queryset(request).filter(series__isnull=True)


@admin.register(Episode)
class EpisodeAdmin(BaseVideoAdmin):
    list_display = ("series", "season_number", "episode_number", "title", "status", "duration", "max_resolution")
    list_filter = ("status", "series")
    list_select_related = ("series",)
    search_fields = ("title", "key", "series__title")
    autocomplete_fields = ("series",)
    fieldsets = (
        (None, {"fields": ("series", "season_number", "episode_number", "title", "description", "source_file", "thumbnail")}),
        ("Conversion", {"fields": CONVERSION_FIELDS}),
    )

    def get_queryset(self, request):
        return super().get_queryset(request).filter(series__isnull=False)

    def get_form(self, request, obj=None, **kwargs):
        form = super().get_form(request, obj, **kwargs)
        for field in ("series", "season_number", "episode_number"):
            form.base_fields[field].required = True
        return form


@admin.register(Video)
class VideoAdmin(BaseVideoAdmin):
    """Hidden from the admin menu; needed for the video search in other admins (e.g. the watchlist)."""

    list_display = ("title", "series", "status", "created_at")

    def has_module_permission(self, request):
        return False
