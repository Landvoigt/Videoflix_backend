from django.db import models

from core.models import BaseModel, BaseQuerySet, unique_key


class CategoryQuerySet(BaseQuerySet):
    def visible_to(self, user):
        from series.models import Series
        from video.models import Video

        films = Video.objects.visible_to(user).movies().values("pk")
        series = Series.objects.visible_to(user).values("pk")
        return self.active().filter(models.Q(films__in=films) | models.Q(series__in=series)).distinct()


class Category(BaseModel):
    name = models.CharField(max_length=50, unique=True)
    key = models.SlugField(max_length=60, unique=True, editable=False)
    position = models.PositiveSmallIntegerField(default=0)

    objects = CategoryQuerySet.as_manager()

    class Meta:
        ordering = ["position", "name"]
        verbose_name_plural = "categories"

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        if not self.key:
            self.key = unique_key(Category, self.name, self.pk)
        super().save(*args, **kwargs)


def active_categories_prefetch(lookup="categories"):
    return models.Prefetch(lookup, queryset=Category.objects.active(), to_attr="active_categories")
