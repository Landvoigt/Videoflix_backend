from django.core.cache import cache
from rest_framework import viewsets
from rest_framework.response import Response

from .models import LIST_CACHE_KEY, Video
from .serializers import VideoSerializer, with_absolute_urls


LIST_CACHE_TIMEOUT = 60 * 60


class VideoViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = VideoSerializer
    lookup_field = "key"
    queryset = Video.objects.ready()

    def list(self, request, *args, **kwargs):
        videos = cache.get(LIST_CACHE_KEY)
        if videos is None:
            videos = list(self.get_serializer(self.get_queryset(), many=True).data)
            cache.set(LIST_CACHE_KEY, videos, LIST_CACHE_TIMEOUT)
        return Response([with_absolute_urls(request, video) for video in videos])

    def retrieve(self, request, *args, **kwargs):
        video = self.get_serializer(self.get_object()).data
        return Response(with_absolute_urls(request, video))
