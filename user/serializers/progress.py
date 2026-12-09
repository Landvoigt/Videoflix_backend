from rest_framework import serializers

from user.models import WatchProgress
from video.serializers import VideoSerializer


class WatchProgressSerializer(serializers.ModelSerializer):
    position = serializers.IntegerField(min_value=0, help_text="Playback position in seconds.")

    class Meta:
        model = WatchProgress
        fields = ["position", "completed", "updated_at"]
        read_only_fields = ["completed", "updated_at"]


class ContinueWatchingSerializer(serializers.Serializer):
    video = VideoSerializer()
    position = serializers.IntegerField()
    updated_at = serializers.DateTimeField()
