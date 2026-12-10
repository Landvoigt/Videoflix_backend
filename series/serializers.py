from rest_framework import serializers

from category.serializers import CategoryKeysField
from video.serializers import VideoSerializer

from .models import Series


class SeriesSerializer(serializers.ModelSerializer):
    thumbnail_url = serializers.CharField(read_only=True, allow_null=True)
    categories = CategoryKeysField()
    season_count = serializers.SerializerMethodField()
    episode_count = serializers.SerializerMethodField()

    class Meta:
        model = Series
        fields = [
            "key",
            "title",
            "description",
            "age_rating",
            "release_year",
            "categories",
            "thumbnail_url",
            "season_count",
            "episode_count",
            "created_at",
        ]

    def get_season_count(self, series) -> int:
        return len({episode.season_number for episode in series.available_episodes})

    def get_episode_count(self, series) -> int:
        return len(series.available_episodes)


class SeriesDetailSerializer(SeriesSerializer):
    episodes = VideoSerializer(source="available_episodes", many=True, read_only=True)

    class Meta(SeriesSerializer.Meta):
        fields = [*SeriesSerializer.Meta.fields, "episodes"]
