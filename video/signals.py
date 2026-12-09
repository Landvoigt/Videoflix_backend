import logging
import shutil

import django_rq
from django.conf import settings
from django.db import transaction
from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver

from .models import Series, Video, invalidate_catalog_cache
from .tasks import convert_video


logger = logging.getLogger(__name__)


@receiver(post_save, sender=Video)
def queue_conversion(sender, instance, **kwargs):
    if getattr(instance, "conversion_requested", False):
        transaction.on_commit(lambda: enqueue_conversion(instance.pk))


def enqueue_conversion(video_id):
    django_rq.enqueue(convert_video, video_id, job_timeout=settings.VIDEO_CONVERSION_TIMEOUT)
    logger.info("Queued video %s for HLS conversion", video_id)


@receiver(post_delete, sender=Video)
def delete_video_files(sender, instance, **kwargs):
    for field in (instance.source_file, instance.poster):
        if field:
            field.storage.delete(field.name)
    if instance.key:
        shutil.rmtree(instance.hls_dir, ignore_errors=True)


@receiver(post_delete, sender=Series)
def delete_series_poster(sender, instance, **kwargs):
    if instance.poster:
        instance.poster.storage.delete(instance.poster.name)


@receiver([post_save, post_delete], sender=Video)
@receiver([post_save, post_delete], sender=Series)
def invalidate_cache(sender, **kwargs):
    invalidate_catalog_cache()
