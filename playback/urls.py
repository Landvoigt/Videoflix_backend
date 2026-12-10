from django.urls import path

from .views import ContinueWatchingView, WatchProgressView

app_name = "playback"

urlpatterns = [
    path("profiles/<int:profile_id>/continue-watching/", ContinueWatchingView.as_view(), name="continue-watching"),
    path("profiles/<int:profile_id>/progress/<slug:video_key>/", WatchProgressView.as_view(), name="progress"),
]
