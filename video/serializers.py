from rest_framework import serializers

from .models import Video


URL_FIELDS = ("hls_url", "poster_url")


class VideoSerializer(serializers.ModelSerializer):
    hls_url = serializers.CharField(read_only=True)
    poster_url = serializers.CharField(read_only=True, allow_null=True)

    class Meta:
        model = Video
        fields = [
            "key",
            "title",
            "description",
            "category",
            "age_rating",
            "release_year",
            "duration",
            "max_resolution",
            "hls_url",
            "poster_url",
            "created_at",
        ]


def with_absolute_urls(request, item):
    return {**item, **{field: request.build_absolute_uri(item[field]) for field in URL_FIELDS if item.get(field)}}
