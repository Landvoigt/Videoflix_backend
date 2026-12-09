from rest_framework import serializers

from user.models import Profile
from video.models import Video


class ProfileSerializer(serializers.ModelSerializer):
    class Meta:
        model = Profile
        fields = ["id", "name", "avatar_id", "language", "created_at"]
        read_only_fields = ["id", "created_at"]

    @property
    def user(self):
        return self.context["request"].user

    def validate_name(self, value):
        duplicates = Profile.objects.filter(user=self.user, name=value)
        if self.instance is not None:
            duplicates = duplicates.exclude(pk=self.instance.pk)
        if duplicates.exists():
            raise serializers.ValidationError("You already have a profile with this name.")
        return value

    def validate(self, attrs):
        if self.instance is None and self.user.profiles.count() >= Profile.MAX_PER_USER:
            raise serializers.ValidationError(f"An account can have at most {Profile.MAX_PER_USER} profiles.")
        return attrs


class WatchlistAddSerializer(serializers.Serializer):
    video_key = serializers.SlugField()

    def validate_video_key(self, value):
        self.video = Video.objects.ready().filter(key=value).first()
        if self.video is None:
            raise serializers.ValidationError("Video not found.")
        return value
