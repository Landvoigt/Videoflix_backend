from django.urls import path

from .views import ContinueWatchingView, WatchHistoryView, WatchProgressView

app_name = "playback"

urlpatterns = [
    path("profiles/<int:profile_id>/continue-watching/", ContinueWatchingView.as_view(), name="continue-watching"),
    path("profiles/<int:profile_id>/progress/", WatchHistoryView.as_view(), name="history"),
    path("profiles/<int:profile_id>/progress/<slug:video_key>/", WatchProgressView.as_view(), name="progress"),
]
