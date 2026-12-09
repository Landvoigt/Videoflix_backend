from django.conf import settings
from django.db import models


class Profile(models.Model):
    MAX_PER_USER = 3

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="profiles")
    name = models.CharField(max_length=40)
    avatar_id = models.PositiveSmallIntegerField()
    language = models.CharField(max_length=10, default="en")
    watchlist = models.ManyToManyField(
        "video.Video", through="WatchlistEntry", related_name="watchlisted_by", blank=True
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]
        constraints = [
            models.UniqueConstraint(fields=["user", "name"], name="unique_profile_name_per_user"),
        ]

    def __str__(self):
        return f"{self.name} ({self.user})"


class WatchlistEntry(models.Model):
    profile = models.ForeignKey(Profile, on_delete=models.CASCADE, related_name="watchlist_entries")
    video = models.ForeignKey("video.Video", on_delete=models.CASCADE, related_name="watchlist_entries")
    added_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-added_at"]
        verbose_name_plural = "watchlist entries"
        constraints = [
            models.UniqueConstraint(fields=["profile", "video"], name="unique_watchlist_entry"),
        ]

    def __str__(self):
        return f"{self.profile.name}: {self.video}"
