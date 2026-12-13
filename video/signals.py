import logging
import shutil

import django_rq
from django.conf import settings
from django.db import transaction
from django.core.exceptions import ValidationError
from django.db.models.signals import m2m_changed, post_delete, post_save
from django.dispatch import receiver

from core.cache import invalidate_catalog_cache
from core.models import delete_file_on_commit

from .models import Episode, Film, Video
from .tasks import convert_video, generate_thumbnail


logger = logging.getLogger(__name__)

VIDEO_CLASSES = (Video, Film, Episode)


def queue_conversion(sender, instance, **kwargs):
    if getattr(instance, "conversion_requested", False):
        transaction.on_commit(lambda: enqueue_conversion(instance.pk))
    elif getattr(instance, "thumbnail_requested", False):
        transaction.on_commit(lambda: django_rq.enqueue(generate_thumbnail, instance.pk))


def enqueue_conversion(video_id):
    django_rq.enqueue(convert_video, video_id, job_timeout=settings.VIDEO_CONVERSION_TIMEOUT)
    logger.info("Queued video %s for HLS conversion", video_id)


def delete_video_files(sender, instance, **kwargs):
    for field in (instance.source_file, instance.thumbnail):
        if field:
            delete_file_on_commit(field.storage, field.name)
    if instance.key:
        hls_dir = instance.hls_dir
        transaction.on_commit(lambda: shutil.rmtree(hls_dir, ignore_errors=True))


def invalidate_cache(sender, **kwargs):
    invalidate_catalog_cache()


@receiver(m2m_changed, sender=Video.categories.through)
def only_films_get_categories(sender, instance, action, reverse, pk_set, **kwargs):
    if action != "pre_add":
        return
    if reverse:
        has_episode = Video.objects.filter(pk__in=pk_set, series__isnull=False).exists()
    else:
        has_episode = instance.is_episode
    if has_episode:
        raise ValidationError("Episodes can't have categories; categorise the series instead.")


@receiver(m2m_changed, sender=Video.users.through)
@receiver(m2m_changed, sender=Video.groups.through)
def sharing_changed(sender, **kwargs):
    invalidate_catalog_cache()


for video_class in VIDEO_CLASSES:
    post_save.connect(queue_conversion, sender=video_class)
    post_save.connect(invalidate_cache, sender=video_class)
    post_delete.connect(delete_video_files, sender=video_class)
    post_delete.connect(invalidate_cache, sender=video_class)
