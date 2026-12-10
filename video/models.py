from datetime import date
from pathlib import Path

from django.conf import settings
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.core.validators import FileExtensionValidator, MinValueValidator
from django.db import models
from django.db.models import Q
from django.utils.text import slugify

from .images import shrink_image, validate_image_content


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

    file_fields: tuple[str, ...] = ("thumbnail",)

    class Meta:
        abstract = True
        ordering = ["-created_at"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._remember_files()

    def __str__(self):
        return self.title

    def refresh_from_db(self, *args, **kwargs):
        super().refresh_from_db(*args, **kwargs)
        self._remember_files()

    def _remember_files(self):
        self._saved_files = {
            field: file.name if file._committed else ""
            for field, file in ((field, getattr(self, field)) for field in self.file_fields)
        }

    def _shrink_new_thumbnail(self, changed):
        if "thumbnail" in changed and self.thumbnail and not self.thumbnail._committed:
            smaller = shrink_image(self.thumbnail.file)
            if smaller is not None:
                self.thumbnail.save(self.thumbnail.name, smaller, save=False)

    def _changed_files(self):
        return [field for field, name in self._saved_files.items() if getattr(self, field).name != name]

    def _delete_replaced_files(self, fields):
        for field in fields:
            old_name = self._saved_files[field]
            if old_name:
                getattr(self, field).storage.delete(old_name)
        self._remember_files()

    @property
    def thumbnail_url(self) -> str | None:
        return self.thumbnail.url if self.thumbnail else None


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
    thumbnail = models.ImageField(
        upload_to="thumbnails/series", blank=True, validators=[FileExtensionValidator(IMAGE_EXTENSIONS), validate_image_content],
        help_text="Leave empty to use the thumbnail of the first episode.",
    )

    objects = SeriesQuerySet.as_manager()

    class Meta(CatalogEntry.Meta):
        verbose_name_plural = "series"

    def save(self, *args, **kwargs):
        if not self.key:
            self.key = unique_key(Series, self.title, self.pk)
        changed = self._changed_files()
        self._shrink_new_thumbnail(changed)
        super().save(*args, **kwargs)
        self._delete_replaced_files(changed)

    @property
    def ready_episodes(self):
        if not hasattr(self, "_ready_episodes"):
            self._ready_episodes = list(self.episodes.ready().in_episode_order())
        return self._ready_episodes

    @property
    def thumbnail_url(self) -> str | None:
        if self.thumbnail:
            return self.thumbnail.url
        return next((episode.thumbnail_url for episode in self.ready_episodes if episode.thumbnail), None)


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
    thumbnail = models.ImageField(
        upload_to="thumbnails/videos", blank=True, validators=[FileExtensionValidator(IMAGE_EXTENSIONS), validate_image_content],
        help_text="Leave empty to use a frame from the video.",
    )
    thumbnail_generated = models.BooleanField(default=False, editable=False)

    status = models.CharField(choices=Status, default=Status.PENDING, max_length=20, editable=False, db_index=True)
    duration = models.DurationField(null=True, blank=True, editable=False)
    max_resolution = models.PositiveSmallIntegerField(null=True, blank=True, editable=False)

    objects = VideoQuerySet.as_manager()

    file_fields = ("source_file", "thumbnail")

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

        changed = self._changed_files()
        self.conversion_requested = bool(self.source_file) and not self.source_file._committed
        if self.conversion_requested:
            self.status = self.Status.PENDING
        if "thumbnail" in changed:
            self.thumbnail_generated = False
            self._shrink_new_thumbnail(changed)
        self.thumbnail_requested = (
            "thumbnail" in changed and not self.thumbnail
            and self.status == self.Status.READY and not self.conversion_requested
        )

        super().save(*args, **kwargs)
        self._delete_replaced_files(changed)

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
    def best_stream_path(self) -> Path:
        return self.hls_dir / f"{self.max_resolution}p.m3u8"
