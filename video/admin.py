from django.contrib import admin, messages

from .models import Series, Video
from .signals import enqueue_conversion


class EpisodeInline(admin.TabularInline):
    model = Video
    extra = 0
    can_delete = False
    show_change_link = True
    fields = ("season_number", "episode_number", "title", "status", "duration")
    readonly_fields = fields
    ordering = ("season_number", "episode_number")

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Series)
class SeriesAdmin(admin.ModelAdmin):
    list_display = ("title", "age_rating", "release_year", "created_at")
    list_filter = ("age_rating",)
    search_fields = ("title", "key")
    readonly_fields = ("key", "created_at", "updated_at")
    fields = ("title", "description", "age_rating", "release_year", "thumbnail", "key", "created_at", "updated_at")
    inlines = [EpisodeInline]


@admin.register(Video)
class VideoAdmin(admin.ModelAdmin):
    list_display = (
        "title", "status", "series", "season_number", "episode_number",
        "age_rating", "release_year", "duration", "max_resolution", "created_at",
    )
    list_filter = ("status", ("series", admin.EmptyFieldListFilter), "series", "age_rating")
    list_select_related = ("series",)
    search_fields = ("title", "key", "series__title")
    autocomplete_fields = ("series",)
    readonly_fields = ("key", "status", "thumbnail_generated", "duration", "max_resolution", "created_at", "updated_at")
    fieldsets = (
        (None, {"fields": ("title", "description", "age_rating", "release_year", "source_file", "thumbnail")}),
        ("Episode", {"fields": ("series", "season_number", "episode_number"), "description": "Leave empty for a movie."}),
        ("Conversion", {"fields": ("key", "status", "thumbnail_generated", "duration", "max_resolution", "created_at", "updated_at")}),
    )
    actions = ["convert_again"]

    @admin.action(description="Convert selected failed or stuck videos again")
    def convert_again(self, request, queryset):
        retryable = [Video.Status.FAILED, Video.Status.PROCESSING]
        videos = list(queryset.filter(status__in=retryable).exclude(source_file=""))
        for video in videos:
            Video.objects.filter(pk=video.pk).update(status=Video.Status.PENDING)
            enqueue_conversion(video.pk)
        self.message_user(request, f"{len(videos)} video(s) queued for conversion.", messages.SUCCESS)
