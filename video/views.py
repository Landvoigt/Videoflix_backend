from django.core.cache import cache
from drf_spectacular.utils import OpenApiParameter, extend_schema, extend_schema_view
from rest_framework import viewsets
from rest_framework.response import Response

from core.cache import MOVIE_LIST_CACHE_KEY

from .models import Video
from .serializers import VideoSerializer, with_absolute_urls


LIST_CACHE_TIMEOUT = 60 * 60


CATEGORY_FILTER = OpenApiParameter("category", str, description="Only items in this category (category key).")


class CachedListMixin:
    """The whole list is cached in Redis; the optional ?category= filter runs on the cached list."""

    list_cache_key: str

    def list(self, request, *args, **kwargs):
        items = cache.get(self.list_cache_key)
        if items is None:
            items = list(self.get_serializer(self.get_queryset(), many=True).data)
            cache.set(self.list_cache_key, items, LIST_CACHE_TIMEOUT)
        category = request.query_params.get("category")
        if category:
            items = [item for item in items if category in item["categories"]]
        return Response(with_absolute_urls(request, items))

    def retrieve(self, request, *args, **kwargs):
        return Response(with_absolute_urls(request, self.get_serializer(self.get_object()).data))


@extend_schema(description="Movies in the list, movies and episodes by key.")
@extend_schema_view(list=extend_schema(parameters=[CATEGORY_FILTER]))
class VideoViewSet(CachedListMixin, viewsets.ReadOnlyModelViewSet):
    serializer_class = VideoSerializer
    lookup_field = "key"
    list_cache_key = MOVIE_LIST_CACHE_KEY

    def get_queryset(self):
        videos = Video.objects.available().select_related("series").with_categories()
        return videos.movies() if self.action == "list" else videos
