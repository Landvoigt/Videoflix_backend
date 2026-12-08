import re

from django.conf import settings
from django.core.cache import cache
from django.http import JsonResponse
from django.views.decorators.http import require_GET
from rest_framework.decorators import api_view
from rest_framework.response import Response

from .models import VIDEO_LIST_CACHE_KEY, Video


VIDEO_LIST_CACHE_TIMEOUT = 60 * 60
SAFE_PARAM = re.compile(r"^[\w-]+$")


@api_view(["GET"])
def get_poster_and_text(request):
    videos = cache.get(VIDEO_LIST_CACHE_KEY)
    if videos is None:
        videos = build_video_list()
        cache.set(VIDEO_LIST_CACHE_KEY, videos, VIDEO_LIST_CACHE_TIMEOUT)
    # URLs are cached relative and made absolute per request (host may differ).
    return Response([
        {
            **video,
            "hlsPlaylistUrl": request.build_absolute_uri(video["hlsPlaylistUrl"]),
            "posterUrlGcs": request.build_absolute_uri(video["posterUrlGcs"]) if video["posterUrlGcs"] else None,
        }
        for video in videos
    ])


def build_video_list():
    # Field names are kept as before so the existing frontend keeps working.
    return [
        {
            "subfolder": video.video_key,
            "title": video.title,
            "description": video.description,
            "category": video.category or "",
            "hlsPlaylistUrl": video.hls_url(),
            "posterUrlGcs": video.poster.url if video.poster else None,
            "age": video.age or "0",
            "resolution": video.resolution or "HD",
            "release_date": video.release_date or "2020",
            "video_duration": video.video_duration or "00:00:00",
        }
        for video in Video.objects.filter(status=Video.Status.READY).order_by("-created_at", "-id")
    ]


@require_GET
def get_preview_video(request):
    video_key = request.GET.get("video_key", "")
    resolution = request.GET.get("resolution", "")
    if not SAFE_PARAM.match(video_key) or not SAFE_PARAM.match(resolution):
        return JsonResponse({"error": "Video key and resolution are required"}, status=400)
    video_url = f"{settings.MEDIA_URL}hls/{video_key}/{resolution}.m3u8"
    return JsonResponse({"video_url": request.build_absolute_uri(video_url)})


@api_view(["GET"])
def get_myFilms(request):
    # Placeholder: will be rebuilt per profile (Profile.liked_list).
    return Response([])
