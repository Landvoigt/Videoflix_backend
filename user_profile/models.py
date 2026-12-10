from django.conf import settings
from django.db import models

from core.models import BaseModel


class Profile(BaseModel):
    MAX_PER_USER = 3

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="profiles")
    name = models.CharField(max_length=40)
    avatar_id = models.PositiveSmallIntegerField()
    language = models.CharField(max_length=10, default="en")

    class Meta:
        ordering = ["created_at"]
        constraints = [
            models.UniqueConstraint(fields=["user", "name"], name="unique_profile_name_per_user"),
        ]

    def __str__(self):
        return f"{self.name} ({self.user})"
