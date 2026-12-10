from django.db import models

from core.models import BaseModel


class WatchlistEntry(BaseModel):
    profile = models.ForeignKey("user_profile.Profile", on_delete=models.CASCADE, related_name="watchlist_entries")
    video = models.ForeignKey("video.Video", on_delete=models.CASCADE, related_name="watchlist_entries")

    class Meta:
        ordering = ["-created_at"]
        verbose_name_plural = "watchlist entries"
        constraints = [
            models.UniqueConstraint(fields=["profile", "video"], name="unique_watchlist_entry"),
        ]

    def __str__(self):
        return f"{self.profile.name}: {self.video}"
