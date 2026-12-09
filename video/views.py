from django.core.cache import cache
from drf_spectacular.utils import extend_schema
from rest_framework import viewsets
from rest_framework.response import Response

from .models import MOVIE_LIST_CACHE_KEY, SERIES_LIST_CACHE_KEY, Series, Video
from .serializers import SeriesDetailSerializer, SeriesSerializer, VideoSerializer, with_absolute_urls


LIST_CACHE_TIMEOUT = 60 * 60


class CachedListMixin:
    list_cache_key: str

    def list(self, request, *args, **kwargs):
        items = cache.get(self.list_cache_key)
        if items is None:
            items = list(self.get_serializer(self.get_queryset(), many=True).data)
            cache.set(self.list_cache_key, items, LIST_CACHE_TIMEOUT)
        return Response(with_absolute_urls(request, items))

    def retrieve(self, request, *args, **kwargs):
        return Response(with_absolute_urls(request, self.get_serializer(self.get_object()).data))


@extend_schema(description="Movies in the list, movies and episodes by key.")
class VideoViewSet(CachedListMixin, viewsets.ReadOnlyModelViewSet):
    serializer_class = VideoSerializer
    lookup_field = "key"
    list_cache_key = MOVIE_LIST_CACHE_KEY

    def get_queryset(self):
        videos = Video.objects.ready().select_related("series")
        return videos.movies() if self.action == "list" else videos


class SeriesViewSet(CachedListMixin, viewsets.ReadOnlyModelViewSet):
    lookup_field = "key"
    list_cache_key = SERIES_LIST_CACHE_KEY
    queryset = Series.objects.with_ready_episodes()

    def get_serializer_class(self):
        return SeriesDetailSerializer if self.action == "retrieve" else SeriesSerializer
