from pathlib import Path

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import FileExtensionValidator, MinValueValidator
from django.db import models
from django.db.models import Q

from category.models import active_categories_prefetch
from core.images import validate_image_content
from core.models import IMAGE_EXTENSIONS, KEY_BASE_LENGTH, BaseQuerySet, Content, unique_key
from core.visibility import access_prefetch, sees_everything, shared_with


VIDEO_EXTENSIONS = ["mp4", "mov", "m4v", "mkv", "webm", "avi"]


class VideoQuerySet(BaseQuerySet):
    def ready(self):
        return self.filter(status=Video.Status.READY)

    def available(self):
        return self.ready().active().filter(Q(series__isnull=True) | Q(series__active=True))

    def visible_to(self, user):
        videos = self.available()
        if sees_everything(user):
            return videos
        series_model = self.model._meta.get_field("series").related_model
        films = Q(series__isnull=True) & shared_with(self.model, user)
        episodes = Q(series__isnull=False) & shared_with(series_model, user, path="series__")
        return videos.filter(films | episodes)

    def with_access(self):
        return self.prefetch_related(*access_prefetch())

    def movies(self):
        return self.filter(series__isnull=True)

    def with_categories(self):
        return self.prefetch_related(active_categories_prefetch())

    def in_episode_order(self):
        return self.order_by("season_number", "episode_number")


class Video(Content):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        PROCESSING = "processing", "Processing"
        READY = "ready", "Ready"
        FAILED = "failed", "Failed"

    series = models.ForeignKey("series.Series", null=True, blank=True, on_delete=models.PROTECT, related_name="episodes")
    categories = models.ManyToManyField(
        "category.Category", blank=True, related_name="films", help_text="Only for films, not for episodes."
    )
    season_number = models.PositiveSmallIntegerField(null=True, blank=True, validators=[MinValueValidator(1)])
    episode_number = models.PositiveSmallIntegerField(null=True, blank=True, validators=[MinValueValidator(1)])

    source_file = models.FileField(upload_to="uploads", blank=True, validators=[FileExtensionValidator(VIDEO_EXTENSIONS)])
    thumbnail = models.ImageField(upload_to="thumbnails/videos", blank=True, validators=[FileExtensionValidator(IMAGE_EXTENSIONS), validate_image_content])
    thumbnail_generated = models.BooleanField(default=False, editable=False)

    status = models.CharField(choices=Status, default=Status.PENDING, max_length=20, editable=False, db_index=True)
    duration = models.DurationField(null=True, blank=True, editable=False)
    max_resolution = models.PositiveSmallIntegerField(null=True, blank=True, editable=False)

    objects = VideoQuerySet.as_manager()

    file_fields = ("source_file", "thumbnail")

    class Meta(Content.Meta):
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
        if self.series_id and self.pk and self.categories.exists():
            raise ValidationError({"series": "Episodes can't have categories. Remove the categories first."})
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
            number = f"-s{self.season_number:02}e{self.episode_number:02}"
            return self.series.key[:KEY_BASE_LENGTH - len(number)] + number  # the number must not be cut off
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


class Film(Video):
    """Admin view on videos without a series (same table as Video)."""

    class Meta:
        proxy = True


class Episode(Video):
    """Admin view on videos that belong to a series (same table as Video)."""

    class Meta:
        proxy = True
        ordering = ["series__title", "season_number", "episode_number"]
