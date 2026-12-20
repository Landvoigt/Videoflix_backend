from rest_framework import serializers

from video.serializers import VideoSerializer

from .models import WatchProgress


MAX_POSITION = 2**31 - 1  # largest value of the database column


class WatchProgressSerializer(serializers.ModelSerializer):
    position = serializers.IntegerField(min_value=0, max_value=MAX_POSITION)

    class Meta:
        model = WatchProgress
        fields = ["position", "completed", "updated_at"]
        read_only_fields = ["completed", "updated_at"]


class ContinueWatchingSerializer(serializers.Serializer):
    video = VideoSerializer()
    position = serializers.IntegerField()
    updated_at = serializers.DateTimeField()
