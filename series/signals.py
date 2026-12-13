from django.db.models.signals import m2m_changed, post_delete, post_save
from django.dispatch import receiver

from core.cache import invalidate_catalog_cache
from core.models import delete_file_on_commit

from .models import Series


@receiver(post_delete, sender=Series)
def delete_thumbnail(sender, instance, **kwargs):
    if instance.thumbnail:
        delete_file_on_commit(instance.thumbnail.storage, instance.thumbnail.name)


@receiver([post_save, post_delete], sender=Series)
@receiver(m2m_changed, sender=Series.users.through)
@receiver(m2m_changed, sender=Series.groups.through)
def invalidate_cache(sender, **kwargs):
    invalidate_catalog_cache()
