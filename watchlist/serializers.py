from rest_framework import serializers

from video.models import Video


class WatchlistAddSerializer(serializers.Serializer):
    video_key = serializers.SlugField()

    def validate_video_key(self, value):
        self.video = Video.objects.visible_to(self.context["request"].user).filter(key=value).first()
        if self.video is None:
            raise serializers.ValidationError("Video not found.")
        return value
