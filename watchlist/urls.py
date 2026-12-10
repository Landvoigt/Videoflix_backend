from django.urls import path

from .views import WatchlistEntryView, WatchlistView

app_name = "watchlist"

urlpatterns = [
    path("profiles/<int:profile_id>/watchlist/", WatchlistView.as_view(), name="watchlist"),
    path("profiles/<int:profile_id>/watchlist/<slug:video_key>/", WatchlistEntryView.as_view(), name="entry"),
]
