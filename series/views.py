from drf_spectacular.utils import extend_schema, extend_schema_view
from rest_framework import viewsets

from core.cache import SERIES_LIST_CACHE_KEY
from video.views import CATEGORY_FILTER, CachedListMixin

from .models import Series
from .serializers import SeriesDetailSerializer, SeriesSerializer


@extend_schema_view(list=extend_schema(parameters=[CATEGORY_FILTER]))
class SeriesViewSet(CachedListMixin, viewsets.ReadOnlyModelViewSet):
    lookup_field = "key"
    list_cache_key = SERIES_LIST_CACHE_KEY

    def get_list_queryset(self):
        return Series.objects.available().with_access()

    def get_queryset(self):
        return Series.objects.visible_to(self.request.user)

    def get_serializer_class(self):
        return SeriesDetailSerializer if self.action == "retrieve" else SeriesSerializer
