from itertools import groupby

from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from .media_links import sign_stream_url
from .models import Series, Video


URL_FIELDS = ("hls_url", "thumbnail_url")


class VideoSerializer(serializers.ModelSerializer):
    hls_url = serializers.CharField(read_only=True)
    thumbnail_url = serializers.CharField(read_only=True, allow_null=True)
    series = serializers.SlugRelatedField(slug_field="key", read_only=True)

    class Meta:
        model = Video
        fields = [
            "key",
            "title",
            "description",
            "age_rating",
            "release_year",
            "series",
            "season_number",
            "episode_number",
            "duration",
            "max_resolution",
            "hls_url",
            "thumbnail_url",
            "created_at",
        ]


class EpisodeSerializer(serializers.ModelSerializer):
    hls_url = serializers.CharField(read_only=True)
    thumbnail_url = serializers.CharField(read_only=True, allow_null=True)

    class Meta:
        model = Video
        fields = [
            "key",
            "title",
            "description",
            "episode_number",
            "duration",
            "max_resolution",
            "hls_url",
            "thumbnail_url",
        ]


class SeasonSerializer(serializers.Serializer):
    number = serializers.IntegerField()
    episodes = EpisodeSerializer(many=True)


class SeriesSerializer(serializers.ModelSerializer):
    thumbnail_url = serializers.CharField(read_only=True, allow_null=True)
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
            "thumbnail_url",
            "season_count",
            "episode_count",
            "created_at",
        ]

    def get_season_count(self, series) -> int:
        return len({episode.season_number for episode in series.ready_episodes})

    def get_episode_count(self, series) -> int:
        return len(series.ready_episodes)


class SeriesDetailSerializer(SeriesSerializer):
    seasons = serializers.SerializerMethodField()

    class Meta(SeriesSerializer.Meta):
        fields = [*SeriesSerializer.Meta.fields, "seasons"]

    @extend_schema_field(SeasonSerializer(many=True))
    def get_seasons(self, series):
        seasons = groupby(series.ready_episodes, key=lambda episode: episode.season_number)
        return SeasonSerializer(
            [{"number": number, "episodes": list(episodes)} for number, episodes in seasons], many=True
        ).data


def with_absolute_urls(request, data):
    """Turns the cacheable relative URLs into absolute ones and signs the stream URLs for this response."""
    if isinstance(data, list):
        return [with_absolute_urls(request, item) for item in data]
    if isinstance(data, dict):
        return {field: _absolute(request, field, value) for field, value in data.items()}
    return data


def _absolute(request, field, value):
    if field not in URL_FIELDS:
        return with_absolute_urls(request, value)
    if not value:
        return value
    if field == "hls_url":
        value = sign_stream_url(value)
    return request.build_absolute_uri(value)
