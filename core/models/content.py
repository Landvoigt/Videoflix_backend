from datetime import date

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models, transaction
from django.utils.text import slugify

from core.images import shrink_image

from .base import BaseModel


IMAGE_EXTENSIONS = ["jpg", "jpeg", "png", "webp"]


def validate_not_in_future(year):
    if year > date.today().year:
        raise ValidationError("The release year can't be in the future.")


# Keys are part of file paths like "thumbnails/generated/<key>.jpg", which must fit into 100 characters.
KEY_BASE_LENGTH = 70


def unique_key(model, base, pk=None):
    base = slugify(base)[:KEY_BASE_LENGTH] or model._meta.model_name
    key, counter = base, 2
    while model.objects.filter(key=key).exclude(pk=pk).exists():
        key = f"{base}-{counter}"
        counter += 1
    return key


def delete_file_on_commit(storage, name):
    transaction.on_commit(lambda: storage.delete(name))


class AgeRating(models.IntegerChoices):
    ALL = 0, "All ages"
    AGE_6 = 6, "6+"
    AGE_12 = 12, "12+"
    AGE_16 = 16, "16+"
    AGE_18 = 18, "18+"


class Content(BaseModel):
    title = models.CharField(max_length=120)
    description = models.TextField(blank=True)
    age_rating = models.PositiveSmallIntegerField(choices=AgeRating, default=AgeRating.ALL)
    release_year = models.PositiveSmallIntegerField(null=True, blank=True, validators=[MinValueValidator(1888), validate_not_in_future])
    key = models.SlugField(max_length=100, unique=True, editable=False)

    private = models.BooleanField(default=False)
    users = models.ManyToManyField(settings.AUTH_USER_MODEL, blank=True, related_name="+")
    groups = models.ManyToManyField("auth.Group", blank=True, related_name="+")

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
        deferred = self.get_deferred_fields()
        self._saved_files = {
            field: file.name if file._committed else ""
            for field, file in ((field, getattr(self, field)) for field in self.file_fields if field not in deferred)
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
                delete_file_on_commit(getattr(self, field).storage, old_name)
        self._remember_files()

    @property
    def thumbnail_url(self) -> str | None:
        return f"{self.thumbnail.url}?v={int(self.updated_at.timestamp())}" if self.thumbnail else None
