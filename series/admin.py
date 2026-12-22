from django.contrib import admin
from django.db.models import Count
from django.urls import reverse
from django.utils.html import format_html

from core.admin import BaseAdmin, duration_text, image_preview

from video.admin import STATUS_COLORS
from video.models import Episode

from .models import Series


class EpisodeInline(admin.TabularInline):
    model = Episode
    extra = 0
    can_delete = False
    show_change_link = True
    fields = ("season_number", "episode_number", "title", "status_label", "length", "active")
    readonly_fields = fields
    ordering = ("season_number", "episode_number")

    def has_add_permission(self, request, obj=None):
        return False

    @admin.display(description="Status")
    def status_label(self, episode):
        return format_html(
            '<span style="color:{};font-weight:600">{}</span>', STATUS_COLORS.get(episode.status, "inherit"), episode.get_status_display()
        )

    @admin.display(description="Duration")
    def length(self, episode):
        return duration_text(episode.duration)


@admin.register(Series)
class SeriesAdmin(BaseAdmin):
    list_display = ("preview", "title", "episode_count", "private", "age_rating", "release_year", "created_at")
    list_display_links = ("preview", "title")
    list_filter = ("private", "categories", "age_rating")
    search_fields = ("title", "key")
    readonly_fields = ("key", "current_thumbnail", "add_episode")
    fieldsets = (
        (None, {"fields": ("title", "description", "categories", "age_rating", "release_year", "thumbnail", "current_thumbnail", "key", "add_episode")}),
        ("Access", {
            "fields": ("private", "users", "groups"),
            "description": "Private: only the users and groups below (and staff) can see it. Public: everybody.",
        }),
    )
    filter_horizontal = ("categories", "groups")
    autocomplete_fields = ("users",)
    inlines = [EpisodeInline]

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(episode_total=Count("episodes"))

    @admin.display(description="", empty_value="")
    def preview(self, series):
        return image_preview(series.thumbnail, height=40)

    @admin.display(description="Current thumbnail")
    def current_thumbnail(self, series):
        if not series.thumbnail:
            return "None – the thumbnail of the first episode is shown instead."
        return image_preview(series.thumbnail, height=140)

    @admin.display(description="Episodes", ordering="episode_total")
    def episode_count(self, series):
        return series.episode_total

    @admin.display(description="Episodes")
    def add_episode(self, series):
        if not series.pk:
            return "Save the series first, then add its episodes."
        url = reverse("admin:video_episode_add") + f"?series={series.pk}"
        return format_html('<a class="button" href="{}">Add episode to this series</a>', url)
