from drf_spectacular.utils import extend_schema
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from user.models import Profile, WatchlistEntry
from user.serializers.profile import ProfileSerializer, WatchlistAddSerializer
from video.models import Video
from video.serializers import VideoSerializer, with_absolute_urls


class ProfileViewSet(viewsets.ModelViewSet):
    serializer_class = ProfileSerializer
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Profile.objects.none()
        return Profile.objects.filter(user=self.request.user)

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)

    @extend_schema(responses=VideoSerializer(many=True))
    @action(detail=True, methods=["get"])
    def watchlist(self, request, pk=None):
        profile = self.get_object()
        videos = Video.objects.ready().filter(watchlist_entries__profile=profile).order_by("-watchlist_entries__added_at")
        return Response([with_absolute_urls(request, item) for item in VideoSerializer(videos, many=True).data])

    @extend_schema(request=WatchlistAddSerializer, responses={201: None, 200: None})
    @watchlist.mapping.post
    def add_to_watchlist(self, request, pk=None):
        profile = self.get_object()
        serializer = WatchlistAddSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        _, created = WatchlistEntry.objects.get_or_create(profile=profile, video=serializer.video)
        return Response(status=status.HTTP_201_CREATED if created else status.HTTP_200_OK)

    @extend_schema(request=None, responses={204: None})
    @action(detail=True, methods=["delete"], url_path=r"watchlist/(?P<video_key>[\w-]+)")
    def remove_from_watchlist(self, request, pk=None, video_key=None):
        profile = self.get_object()
        WatchlistEntry.objects.filter(profile=profile, video__key=video_key).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
