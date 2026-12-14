from django.core.validators import FileExtensionValidator
from django.db import models
from django.db.models import Exists, OuterRef

from category.models import active_categories_prefetch
from core.images import validate_image_content
from core.models import IMAGE_EXTENSIONS, BaseQuerySet, Content, unique_key
from core.visibility import access_prefetch, sees_everything, shared_with
from video.models import Video


class SeriesQuerySet(BaseQuerySet):
    def visible_to(self, user):
        series = self.available()
        return series if sees_everything(user) else series.filter(shared_with(self.model, user))

    def with_access(self):
        return self.prefetch_related(*access_prefetch())

    def available(self):
        episodes = Video.objects.available().select_related("series").in_episode_order()
        has_episode = Exists(Video.objects.available().filter(series=OuterRef("pk")))
        return (
            self.active()
            .filter(has_episode)
            .prefetch_related(
                models.Prefetch("episodes", queryset=episodes, to_attr="_available_episodes"),
                active_categories_prefetch(),
            )
        )


class Series(Content):
    thumbnail = models.ImageField(upload_to="thumbnails/series", blank=True, validators=[FileExtensionValidator(IMAGE_EXTENSIONS), validate_image_content])
    categories = models.ManyToManyField("category.Category", blank=True, related_name="series")

    objects = SeriesQuerySet.as_manager()

    class Meta(Content.Meta):
        verbose_name_plural = "series"

    def save(self, *args, **kwargs):
        if not self.key:
            self.key = unique_key(Series, self.title, self.pk)
        changed = self._changed_files()
        self._shrink_new_thumbnail(changed)
        super().save(*args, **kwargs)
        self._delete_replaced_files(changed)

    @property
    def available_episodes(self):
        if not hasattr(self, "_available_episodes"):
            self._available_episodes = list(self.episodes.available().select_related("series").in_episode_order())
        return self._available_episodes

    @property
    def thumbnail_url(self) -> str | None:
        if self.thumbnail:
            return self.thumbnail.url
        return next((episode.thumbnail_url for episode in self.available_episodes if episode.thumbnail), None)
