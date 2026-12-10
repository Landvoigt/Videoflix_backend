from rest_framework import serializers

from category.serializers import CategoryKeysField

from .media_links import sign_stream_url
from .models import Video


URL_FIELDS = ("hls_url", "thumbnail_url")


class VideoSerializer(serializers.ModelSerializer):
    hls_url = serializers.CharField(read_only=True)
    thumbnail_url = serializers.CharField(read_only=True, allow_null=True)
    series = serializers.SlugRelatedField(slug_field="key", read_only=True)
    categories = CategoryKeysField()

    class Meta:
        model = Video
        fields = [
            "key",
            "title",
            "description",
            "age_rating",
            "release_year",
            "categories",
            "series",
            "season_number",
            "episode_number",
            "duration",
            "max_resolution",
            "hls_url",
            "thumbnail_url",
            "created_at",
        ]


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
