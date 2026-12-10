from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver

from core.cache import invalidate_catalog_cache

from .models import Series


@receiver(post_delete, sender=Series)
def delete_thumbnail(sender, instance, **kwargs):
    if instance.thumbnail:
        instance.thumbnail.storage.delete(instance.thumbnail.name)


@receiver([post_save, post_delete], sender=Series)
def invalidate_cache(sender, **kwargs):
    invalidate_catalog_cache()
