from datetime import date
from pathlib import Path

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import FileExtensionValidator, MinValueValidator
from django.db import models
from django.utils.text import slugify


LIST_CACHE_KEY = "video:list"
VIDEO_EXTENSIONS = ["mp4", "mov", "m4v", "mkv", "webm", "avi"]


def validate_not_in_future(year):
    if year > date.today().year:
        raise ValidationError("The release year can't be in the future.")


class VideoQuerySet(models.QuerySet):
    def ready(self):
        return self.filter(status=Video.Status.READY)


class Video(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        PROCESSING = "processing", "Processing"
        READY = "ready", "Ready"
        FAILED = "failed", "Failed"

    class Category(models.TextChoices):
        MOVIE = "movie", "Movie"
        SERIES = "series", "Series"

    class AgeRating(models.IntegerChoices):
        ALL = 0, "All ages"
        AGE_6 = 6, "6+"
        AGE_12 = 12, "12+"
        AGE_16 = 16, "16+"
        AGE_18 = 18, "18+"

    title = models.CharField(max_length=120)
    description = models.TextField(blank=True)
    category = models.CharField(choices=Category, default=Category.MOVIE, max_length=20)
    age_rating = models.PositiveSmallIntegerField(choices=AgeRating, default=AgeRating.ALL)
    release_year = models.PositiveSmallIntegerField(
        null=True, blank=True, validators=[MinValueValidator(1888), validate_not_in_future]
    )

    source_file = models.FileField(
        upload_to="uploads", blank=True, validators=[FileExtensionValidator(VIDEO_EXTENSIONS)]
    )

    key = models.SlugField(max_length=100, unique=True, editable=False)
    status = models.CharField(choices=Status, default=Status.PENDING, max_length=20, editable=False, db_index=True)
    poster = models.FileField(upload_to="posters", blank=True, editable=False)
    duration = models.DurationField(null=True, blank=True, editable=False)
    max_resolution = models.PositiveSmallIntegerField(null=True, blank=True, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = VideoQuerySet.as_manager()

    class Meta:
        ordering = ["-created_at"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._saved_source_name = self.source_file.name

    def __str__(self):
        return self.title

    def clean(self):
        if not self.pk and not self.source_file:
            raise ValidationError({"source_file": "Please upload a video file."})

    def save(self, *args, **kwargs):
        if not self.key:
            self.key = self._generate_unique_key()

        self.conversion_requested = bool(self.source_file) and not self.source_file._committed
        if self.conversion_requested:
            self.status = self.Status.PENDING
        is_replacement = self.conversion_requested and not self._state.adding
        replaced_source = self._saved_source_name if is_replacement else ""

        super().save(*args, **kwargs)

        if replaced_source:
            self.source_file.storage.delete(replaced_source)
        self._saved_source_name = self.source_file.name

    def _generate_unique_key(self):
        base = slugify(self.title)[:90] or "video"
        key, counter = base, 2
        while Video.objects.filter(key=key).exclude(pk=self.pk).exists():
            key = f"{base}-{counter}"
            counter += 1
        return key

    @property
    def hls_dir(self) -> Path:
        return Path(settings.MEDIA_ROOT) / "hls" / self.key

    @property
    def hls_url(self) -> str:
        return f"{settings.MEDIA_URL}hls/{self.key}/master.m3u8"

    @property
    def poster_url(self) -> str | None:
        return self.poster.url if self.poster else None
