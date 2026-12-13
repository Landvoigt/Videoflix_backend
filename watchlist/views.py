from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from video.models import Video
from video.serializers import VideoSerializer, with_absolute_urls
from user_profile.mixins import ProfileScopedMixin

from .models import WatchlistEntry
from .serializers import WatchlistAddSerializer


class WatchlistView(ProfileScopedMixin, APIView):
    @extend_schema(responses=VideoSerializer(many=True))
    def get(self, request, profile_id):
        videos = (
            Video.objects.visible_to(request.user)
            .filter(watchlist_entries__profile=self.get_profile(), watchlist_entries__active=True)
            .select_related("series").with_categories().order_by("-watchlist_entries__created_at")
        )
        return Response(with_absolute_urls(request, VideoSerializer(videos, many=True).data))

    @extend_schema(request=WatchlistAddSerializer, responses={201: None, 200: None})
    def post(self, request, profile_id):
        profile = self.get_profile()
        serializer = WatchlistAddSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        entry, created = WatchlistEntry.objects.get_or_create(profile=profile, video=serializer.video)
        if not created and not entry.active:
            entry.active = True
            entry.save(update_fields=["active"])
            created = True
        return Response(status=status.HTTP_201_CREATED if created else status.HTTP_200_OK)


class WatchlistEntryView(ProfileScopedMixin, APIView):
    @extend_schema(request=None, responses={204: None})
    def delete(self, request, profile_id, video_key):
        WatchlistEntry.objects.filter(profile=self.get_profile(), video__key=video_key).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
