from django.contrib import admin

from .models import Video


@admin.register(Video)
class VideoAdmin(admin.ModelAdmin):
    list_display = ('id', 'title', 'status', 'category', 'video_key', 'video_duration', 'age', 'resolution', 'release_date', 'created_at')
    list_filter = ('status', 'category')
    search_fields = ('title', 'video_key')
    readonly_fields = ('video_key', 'status', 'poster', 'video_duration')
