import logging
import shutil

import django_rq
from django.conf import settings
from django.core.cache import cache
from django.db import transaction
from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver

from .models import VIDEO_LIST_CACHE_KEY, Video
from .tasks import convert_video


logger = logging.getLogger(__name__)


@receiver(post_save, sender=Video)
def enqueue_conversion(sender, instance, created, **kwargs):
    if created and instance.video_file:
        transaction.on_commit(lambda: enqueue_video_conversion(instance.pk))


def enqueue_video_conversion(video_id):
    queue = django_rq.get_queue("default")
    queue.enqueue(convert_video, video_id, job_timeout=settings.VIDEO_CONVERSION_TIMEOUT)
    logger.info("Video %s für HLS-Konvertierung eingereiht", video_id)


@receiver(post_delete, sender=Video)
def delete_video_files(sender, instance, **kwargs):
    for field in (instance.video_file, instance.poster):
        if field:
            field.storage.delete(field.name)
    if instance.video_key:
        shutil.rmtree(instance.hls_dir, ignore_errors=True)


@receiver([post_save, post_delete], sender=Video)
def invalidate_video_list_cache(sender, **kwargs):
    cache.delete(VIDEO_LIST_CACHE_KEY)
