from django.contrib import admin, messages
from django.utils.html import format_html

from core.admin import BaseAdmin, duration_text, image_preview

from .models import Episode, Film, Video
from .signals import enqueue_conversion


CONVERSION_FIELDS = ("key", "status_badge", "thumbnail_generated", "length", "resolution")

STATUS_COLORS = {
    Video.Status.PENDING: "#b7791f",
    Video.Status.PROCESSING: "#2b6cb0",
    Video.Status.READY: "#2f855a",
    Video.Status.FAILED: "#c53030",
}


class BaseVideoAdmin(BaseAdmin):
    search_fields = ("title", "key")
    readonly_fields = (*CONVERSION_FIELDS, "current_thumbnail")
    actions = ["convert_again"]

    class Media:
        js = ("video/admin/upload_progress.js",)
        css = {"all": ("video/admin/upload_progress.css",)}

    @admin.action(description="Convert selected failed or stuck videos again")
    def convert_again(self, request, queryset):
        retryable = [Video.Status.FAILED, Video.Status.PROCESSING]
        videos = list(queryset.filter(status__in=retryable).exclude(source_file=""))
        for video in videos:
            Video.objects.filter(pk=video.pk).update(status=Video.Status.PENDING)
            enqueue_conversion(video.pk)
        self.message_user(request, f"{len(videos)} video(s) queued for conversion.", messages.SUCCESS)

    @admin.display(description="", empty_value="")
    def preview(self, video):
        return image_preview(video.thumbnail, height=40)

    @admin.display(description="Current thumbnail")
    def current_thumbnail(self, video):
        if not video.thumbnail:
            return "None yet – without an upload, a frame of the video is used after the conversion."
        return image_preview(video.thumbnail, height=140)

    @admin.display(description="Status", ordering="status")
    def status_badge(self, video):
        badge = format_html(
            '<span style="display:inline-block;padding:2px 9px;border-radius:10px;color:#fff;background:{};font-weight:600">{}</span>',
            STATUS_COLORS.get(video.status, "#718096"),
            video.get_status_display(),
        )
        if video.status in (Video.Status.PENDING, Video.Status.PROCESSING):
            return format_html('{} <span style="color:var(--body-quiet-color)">– reload the page to see progress</span>', badge)
        return badge

    @admin.display(description="Duration", ordering="duration")
    def length(self, video):
        return duration_text(video.duration)

    @admin.display(description="Resolution", ordering="max_resolution")
    def resolution(self, video):
        return f"{video.max_resolution}p" if video.max_resolution else "–"


@admin.register(Film)
class FilmAdmin(BaseVideoAdmin):
    list_display = ("preview", "title", "status_badge", "private", "age_rating", "release_year", "length", "resolution", "created_at")
    list_display_links = ("preview", "title")
    list_filter = ("status", "private", "categories", "age_rating")
    fieldsets = (
        (None, {"fields": ("title", "description", "categories", "age_rating", "release_year", "source_file", "thumbnail", "current_thumbnail")}),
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
    list_display = ("preview", "series", "season_number", "episode_number", "title", "status_badge", "length", "resolution")
    list_display_links = ("preview", "series", "title")
    list_filter = ("status", "series")
    list_select_related = ("series",)
    search_fields = ("title", "key", "series__title")
    autocomplete_fields = ("series",)
    fieldsets = (
        (None, {"fields": ("series", "season_number", "episode_number", "title", "description", "source_file", "thumbnail", "current_thumbnail")}),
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

    list_display = ("title", "series", "status_badge", "created_at")

    def has_module_permission(self, request):
        return False
