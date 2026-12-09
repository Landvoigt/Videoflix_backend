from django.db import models


class WatchProgress(models.Model):
    COMPLETION_RATIO = 0.95

    profile = models.ForeignKey("user.Profile", on_delete=models.CASCADE, related_name="watch_progress")
    video = models.ForeignKey("video.Video", on_delete=models.CASCADE, related_name="watch_progress")
    position = models.PositiveIntegerField(help_text="Playback position in seconds.")
    completed = models.BooleanField(default=False)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at"]
        verbose_name_plural = "watch progress"
        constraints = [
            models.UniqueConstraint(fields=["profile", "video"], name="unique_watch_progress"),
        ]
        indexes = [
            models.Index(fields=["profile", "completed", "-updated_at"], name="continue_watching_idx"),
        ]

    def __str__(self):
        return f"{self.profile.name}: {self.video} at {self.position}s"

    @classmethod
    def record(cls, profile, video, position):
        total = int(video.duration.total_seconds()) if video.duration else None
        if total is not None:
            position = min(position, total)
        completed = total is not None and position >= total * cls.COMPLETION_RATIO
        progress, _ = cls.objects.update_or_create(
            profile=profile, video=video, defaults={"position": position, "completed": completed}
        )
        return progress
