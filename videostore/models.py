from datetime import date
from pathlib import Path

from django.conf import settings
from django.db import models
from django.utils.text import slugify


VIDEO_LIST_CACHE_KEY = "videostore:video_list"

AGE_CHOICES = [
    ("0", "Ohne Altersbeschränkung"),
    ("6", "Ab 6 Jahren"),
    ("12", "Ab 12 Jahren"),
    ("16", "Ab 16 Jahren"),
    ("18", "Ab 18 Jahren"),
]

FIRST_RELEASE_YEAR = 2019


def release_year_choices():
    # Callable: always up to the current year, without a new migration every year.
    return [(str(year), str(year)) for year in range(FIRST_RELEASE_YEAR, date.today().year + 1)]

CATEGORY_CHOICES = [
    ("serie", "serie"),
    ("film", "film")
]

RESOLUTION_CHOICES = [
    ("HD", "HD"),
    ("4K", "4K")
]


class Video(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Wartet auf Konvertierung"
        PROCESSING = "processing", "Wird konvertiert"
        READY = "ready", "Bereit"
        FAILED = "failed", "Fehlgeschlagen"

    created_at = models.DateField(default=date.today)
    title = models.CharField(max_length=80)
    description = models.CharField(max_length=500)
    video_file = models.FileField(upload_to="videos", blank=True, null=True)
    video_key = models.SlugField(max_length=100, unique=True, blank=True, null=True, editable=False)
    poster = models.FileField(upload_to="posters", blank=True, null=True, editable=False)
    status = models.CharField(choices=Status, default=Status.PENDING, max_length=20, editable=False)
    category = models.CharField(choices=CATEGORY_CHOICES, max_length=50, blank=True, null=True)
    age = models.CharField(choices=AGE_CHOICES, max_length=10, blank=True, null=True)
    resolution = models.CharField(choices=RESOLUTION_CHOICES, max_length=20, blank=True, null=True)
    release_date = models.CharField(choices=release_year_choices, max_length=4, blank=True, null=True)
    video_duration = models.CharField(max_length=20, blank=True, null=True, editable=False)

    def __str__(self):
        return self.title

    def save(self, *args, **kwargs):
        if not self.video_key:
            self.video_key = self._generate_unique_key()
        super().save(*args, **kwargs)

    def _generate_unique_key(self):
        source = Path(self.video_file.name).stem if self.video_file else self.title
        base = slugify(source)[:90] or "video"
        key, counter = base, 2
        while Video.objects.filter(video_key=key).exclude(pk=self.pk).exists():
            key = f"{base}-{counter}"
            counter += 1
        return key

    @property
    def hls_dir(self) -> Path:
        return Path(settings.MEDIA_ROOT) / "hls" / self.video_key

    def hls_url(self, playlist: str = "master") -> str:
        return f"{settings.MEDIA_URL}hls/{self.video_key}/{playlist}.m3u8"
