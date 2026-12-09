from datetime import date
from pathlib import Path

from django.conf import settings
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.core.validators import FileExtensionValidator, MinValueValidator
from django.db import models
from django.db.models import Q
from django.utils.text import slugify


MOVIE_LIST_CACHE_KEY = "video:list"
SERIES_LIST_CACHE_KEY = "series:list"
VIDEO_EXTENSIONS = ["mp4", "mov", "m4v", "mkv", "webm", "avi"]
IMAGE_EXTENSIONS = ["jpg", "jpeg", "png", "webp"]


def invalidate_catalog_cache():
    cache.delete_many([MOVIE_LIST_CACHE_KEY, SERIES_LIST_CACHE_KEY])


def validate_not_in_future(year):
    if year > date.today().year:
        raise ValidationError("The release year can't be in the future.")


def unique_key(model, base, pk=None):
    base = slugify(base)[:90] or model._meta.model_name
    key, counter = base, 2
    while model.objects.filter(key=key).exclude(pk=pk).exists():
        key = f"{base}-{counter}"
        counter += 1
    return key


class AgeRating(models.IntegerChoices):
    ALL = 0, "All ages"
    AGE_6 = 6, "6+"
    AGE_12 = 12, "12+"
    AGE_16 = 16, "16+"
    AGE_18 = 18, "18+"


class CatalogEntry(models.Model):
    title = models.CharField(max_length=120)
    description = models.TextField(blank=True)
    age_rating = models.PositiveSmallIntegerField(choices=AgeRating, default=AgeRating.ALL)
    release_year = models.PositiveSmallIntegerField(
        null=True, blank=True, validators=[MinValueValidator(1888), validate_not_in_future]
    )
    key = models.SlugField(max_length=100, unique=True, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True
        ordering = ["-created_at"]

    def __str__(self):
        return self.title


class VideoQuerySet(models.QuerySet):
    def ready(self):
        return self.filter(status=Video.Status.READY)

    def movies(self):
        return self.filter(series__isnull=True)

    def in_episode_order(self):
        return self.order_by("season_number", "episode_number")


class SeriesQuerySet(models.QuerySet):
    def with_ready_episodes(self):
        episodes = Video.objects.ready().in_episode_order()
        return self.filter(episodes__status=Video.Status.READY).distinct().prefetch_related(
            models.Prefetch("episodes", queryset=episodes, to_attr="_ready_episodes")
        )


class Series(CatalogEntry):
    poster = models.FileField(
        upload_to="posters/series", blank=True, validators=[FileExtensionValidator(IMAGE_EXTENSIONS)]
    )

    objects = SeriesQuerySet.as_manager()

    class Meta(CatalogEntry.Meta):
        verbose_name_plural = "series"

    def save(self, *args, **kwargs):
        if not self.key:
            self.key = unique_key(Series, self.title, self.pk)
        super().save(*args, **kwargs)

    @property
    def ready_episodes(self):
        if not hasattr(self, "_ready_episodes"):
            self._ready_episodes = list(self.episodes.ready().in_episode_order())
        return self._ready_episodes

    @property
    def poster_url(self) -> str | None:
        if self.poster:
            return self.poster.url
        return next((episode.poster_url for episode in self.ready_episodes if episode.poster), None)


class Video(CatalogEntry):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        PROCESSING = "processing", "Processing"
        READY = "ready", "Ready"
        FAILED = "failed", "Failed"

    series = models.ForeignKey(
        Series, null=True, blank=True, on_delete=models.PROTECT, related_name="episodes",
        help_text="Leave empty for a movie.",
    )
    season_number = models.PositiveSmallIntegerField(null=True, blank=True, validators=[MinValueValidator(1)])
    episode_number = models.PositiveSmallIntegerField(null=True, blank=True, validators=[MinValueValidator(1)])

    source_file = models.FileField(
        upload_to="uploads", blank=True, validators=[FileExtensionValidator(VIDEO_EXTENSIONS)]
    )

    status = models.CharField(choices=Status, default=Status.PENDING, max_length=20, editable=False, db_index=True)
    poster = models.FileField(upload_to="posters", blank=True, editable=False)
    duration = models.DurationField(null=True, blank=True, editable=False)
    max_resolution = models.PositiveSmallIntegerField(null=True, blank=True, editable=False)

    objects = VideoQuerySet.as_manager()

    class Meta(CatalogEntry.Meta):
        constraints = [
            models.CheckConstraint(
                condition=(
                    Q(series__isnull=True, season_number__isnull=True, episode_number__isnull=True)
                    | Q(series__isnull=False, season_number__isnull=False, episode_number__isnull=False)
                ),
                name="episode_has_series_season_and_number",
            ),
            models.UniqueConstraint(
                fields=["series", "season_number", "episode_number"], name="unique_episode_per_series"
            ),
        ]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._saved_source_name = self.source_file.name

    def clean(self):
        if not self.pk and not self.source_file:
            raise ValidationError({"source_file": "Please upload a video file."})
        if self.series_id and (self.season_number is None or self.episode_number is None):
            raise ValidationError("An episode needs a season and an episode number.")
        if not self.series_id and (self.season_number is not None or self.episode_number is not None):
            raise ValidationError({"series": "Season and episode numbers need a series."})

    def save(self, *args, **kwargs):
        if not self.key:
            self.key = unique_key(Video, self._key_base(), self.pk)

        self.conversion_requested = bool(self.source_file) and not self.source_file._committed
        if self.conversion_requested:
            self.status = self.Status.PENDING
        is_replacement = self.conversion_requested and not self._state.adding
        replaced_source = self._saved_source_name if is_replacement else ""

        super().save(*args, **kwargs)

        if replaced_source:
            self.source_file.storage.delete(replaced_source)
        self._saved_source_name = self.source_file.name

    def _key_base(self):
        if self.is_episode:
            return f"{self.series.key}-s{self.season_number:02}e{self.episode_number:02}"
        return self.title

    @property
    def is_episode(self) -> bool:
        return self.series_id is not None

    @property
    def hls_dir(self) -> Path:
        return Path(settings.MEDIA_ROOT) / "hls" / self.key

    @property
    def hls_url(self) -> str:
        return f"{settings.MEDIA_URL}hls/{self.key}/master.m3u8"

    @property
    def poster_url(self) -> str | None:
        return self.poster.url if self.poster else None
