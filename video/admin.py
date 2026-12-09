from django.contrib import admin, messages

from .models import Video
from .signals import enqueue_conversion


@admin.register(Video)
class VideoAdmin(admin.ModelAdmin):
    list_display = ("title", "status", "category", "age_rating", "release_year", "duration", "max_resolution", "created_at")
    list_filter = ("status", "category", "age_rating")
    search_fields = ("title", "key")
    readonly_fields = ("key", "status", "poster", "duration", "max_resolution", "created_at", "updated_at")
    fields = (
        "title", "description", "category", "age_rating", "release_year", "source_file",
        "key", "status", "poster", "duration", "max_resolution", "created_at", "updated_at",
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
