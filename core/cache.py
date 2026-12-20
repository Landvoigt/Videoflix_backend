from django.core.cache import cache
from django.db import transaction


MOVIE_LIST_CACHE_KEY = "video:list"
SERIES_LIST_CACHE_KEY = "series:list"


def invalidate_catalog_cache():
    """Now and after the commit: until then another request could cache the old rows again."""
    delete_catalog_cache()
    if transaction.get_connection().in_atomic_block:
        transaction.on_commit(delete_catalog_cache)


def delete_catalog_cache():
    cache.delete_many([MOVIE_LIST_CACHE_KEY, SERIES_LIST_CACHE_KEY])
