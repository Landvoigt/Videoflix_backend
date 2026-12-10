from rest_framework import serializers

from video.serializers import VideoSerializer

from .models import WatchProgress


class WatchProgressSerializer(serializers.ModelSerializer):
    position = serializers.IntegerField(min_value=0)

    class Meta:
        model = WatchProgress
        fields = ["position", "completed", "updated_at"]
        read_only_fields = ["completed", "updated_at"]


class ContinueWatchingSerializer(serializers.Serializer):
    video = VideoSerializer()
    position = serializers.IntegerField()
    updated_at = serializers.DateTimeField()
