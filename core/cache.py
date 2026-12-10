from django.core.cache import cache


MOVIE_LIST_CACHE_KEY = "video:list"
SERIES_LIST_CACHE_KEY = "series:list"
CATEGORY_LIST_CACHE_KEY = "category:list"


def invalidate_catalog_cache():
    cache.delete_many([MOVIE_LIST_CACHE_KEY, SERIES_LIST_CACHE_KEY, CATEGORY_LIST_CACHE_KEY])
