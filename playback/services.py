from dataclasses import dataclass
from datetime import datetime

from django.db.models import Q

from category.models import active_categories_prefetch
from video.models import Video

from .models import WatchProgress


@dataclass(frozen=True)
class ContinueWatchingItem:
    video: Video
    position: int
    updated_at: datetime


class ContinueWatching:
    MAX_ITEMS = 20

    def __init__(self, profile):
        self.profile = profile

    def items(self):
        entries = (
            WatchProgress.objects.active()
            .filter(profile=self.profile, video__in=Video.objects.visible_to(self.profile.user))
            .select_related("video__series")
            .prefetch_related(active_categories_prefetch("video__categories"))
            .order_by("-updated_at")
        )
        items, seen_series = [], set()
        for entry in entries.iterator(chunk_size=50):
            item = self._item_for(entry, seen_series)
            if item is not None:
                items.append(item)
            if len(items) == self.MAX_ITEMS:
                break
        return items

    def _item_for(self, entry, seen_series):
        video = entry.video
        if not video.is_episode:
            return None if entry.completed else ContinueWatchingItem(video, entry.position, entry.updated_at)
        if video.series_id in seen_series:
            return None
        seen_series.add(video.series_id)
        if not entry.completed:
            return ContinueWatchingItem(video, entry.position, entry.updated_at)
        next_episode = self.next_episode(video)
        if next_episode is None:
            return None
        saved = WatchProgress.objects.active().filter(profile=self.profile, video=next_episode, completed=False).first()
        return ContinueWatchingItem(next_episode, saved.position if saved else 0, entry.updated_at)

    def next_episode(self, episode):
        later = Q(season_number=episode.season_number, episode_number__gt=episode.episode_number) | Q(
            season_number__gt=episode.season_number
        )
        return (
            Video.objects.visible_to(self.profile.user).filter(later, series_id=episode.series_id)
            .select_related("series").in_episode_order().first()
        )
