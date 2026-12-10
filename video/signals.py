import logging
import shutil

import django_rq
from django.conf import settings
from django.db import transaction
from django.db.models.signals import post_delete, post_save

from core.cache import invalidate_catalog_cache

from .models import Episode, Film, Video
from .tasks import convert_video, generate_thumbnail


logger = logging.getLogger(__name__)

# Django sends signals with the class that was saved, so the admin proxies need their own connection.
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
            field.storage.delete(field.name)
    if instance.key:
        shutil.rmtree(instance.hls_dir, ignore_errors=True)


def invalidate_cache(sender, **kwargs):
    invalidate_catalog_cache()


for video_class in VIDEO_CLASSES:
    post_save.connect(queue_conversion, sender=video_class)
    post_save.connect(invalidate_cache, sender=video_class)
    post_delete.connect(delete_video_files, sender=video_class)
    post_delete.connect(invalidate_cache, sender=video_class)
