from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.decorators import action
from rest_framework.response import Response

from user.models import WatchProgress
from user.serializers.progress import ContinueWatchingSerializer, WatchProgressSerializer
from user.services.continue_watching import ContinueWatching
from video.models import Video
from video.serializers import with_absolute_urls


class WatchProgressMixin:
    @extend_schema(responses=ContinueWatchingSerializer(many=True))
    @action(detail=True, methods=["get"], url_path="continue-watching")
    def continue_watching(self, request, pk=None):
        items = ContinueWatching(self.get_object()).items()
        return Response(with_absolute_urls(request, ContinueWatchingSerializer(items, many=True).data))

    @extend_schema(responses=WatchProgressSerializer)
    @action(detail=True, methods=["get"], url_path=r"progress/(?P<video_key>[\w-]+)")
    def progress(self, request, pk=None, video_key=None):
        progress = get_object_or_404(WatchProgress, profile=self.get_object(), video__key=video_key)
        return Response(WatchProgressSerializer(progress).data)

    @extend_schema(request=WatchProgressSerializer, responses=WatchProgressSerializer)
    @progress.mapping.put
    def save_progress(self, request, pk=None, video_key=None):
        profile = self.get_object()
        video = get_object_or_404(Video.objects.ready(), key=video_key)
        serializer = WatchProgressSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        progress = WatchProgress.record(profile, video, serializer.validated_data["position"])
        return Response(WatchProgressSerializer(progress).data)

    @extend_schema(request=None, responses={204: None})
    @progress.mapping.delete
    def delete_progress(self, request, pk=None, video_key=None):
        WatchProgress.objects.filter(profile=self.get_object(), video__key=video_key).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
