from rest_framework import viewsets

from core.cache import SERIES_LIST_CACHE_KEY
from video.views import CachedListMixin

from .models import Series
from .serializers import SeriesDetailSerializer, SeriesSerializer


class SeriesViewSet(CachedListMixin, viewsets.ReadOnlyModelViewSet):
    lookup_field = "key"
    list_cache_key = SERIES_LIST_CACHE_KEY
    queryset = Series.objects.available()

    def get_serializer_class(self):
        return SeriesDetailSerializer if self.action == "retrieve" else SeriesSerializer
