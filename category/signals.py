from django.db.models.signals import m2m_changed, post_delete, post_save
from django.dispatch import receiver

from core.cache import invalidate_catalog_cache
from series.models import Series
from video.models import Video

from .models import Category


@receiver([post_save, post_delete], sender=Category)
@receiver(m2m_changed, sender=Video.categories.through)
@receiver(m2m_changed, sender=Series.categories.through)
def invalidate_cache(sender, **kwargs):
    invalidate_catalog_cache()
