from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from video.models import Video
from video.serializers import with_absolute_urls
from user_profile.mixins import ProfileScopedMixin

from .models import WatchProgress
from .serializers import ContinueWatchingSerializer, WatchProgressSerializer
from .services import ContinueWatching


class ContinueWatchingView(ProfileScopedMixin, APIView):
    @extend_schema(responses=ContinueWatchingSerializer(many=True))
    def get(self, request, profile_id):
        items = ContinueWatching(self.get_profile()).items()
        return Response(with_absolute_urls(request, ContinueWatchingSerializer(items, many=True).data))


class WatchHistoryView(ProfileScopedMixin, APIView):
    @extend_schema(request=None, responses={204: None})
    def delete(self, request, profile_id):
        """Forgets every saved position of the profile (empties "continue watching")."""
        WatchProgress.objects.filter(profile=self.get_profile()).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class WatchProgressView(ProfileScopedMixin, APIView):
    @extend_schema(responses=WatchProgressSerializer)
    def get(self, request, profile_id, video_key):
        progress = get_object_or_404(WatchProgress.objects.active(), profile=self.get_profile(), video__key=video_key)
        return Response(WatchProgressSerializer(progress).data)

    @extend_schema(request=WatchProgressSerializer, responses=WatchProgressSerializer)
    def put(self, request, profile_id, video_key):
        profile = self.get_profile()
        video = get_object_or_404(Video.objects.visible_to(request.user), key=video_key)
        serializer = WatchProgressSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        progress = WatchProgress.record(profile, video, serializer.validated_data["position"])
        return Response(WatchProgressSerializer(progress).data)

    @extend_schema(request=None, responses={204: None})
    def delete(self, request, profile_id, video_key):
        WatchProgress.objects.filter(profile=self.get_profile(), video__key=video_key).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
