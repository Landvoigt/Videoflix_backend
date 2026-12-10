from django.core.cache import cache
from drf_spectacular.utils import extend_schema
from rest_framework.response import Response
from rest_framework.views import APIView

from core.cache import CATEGORY_LIST_CACHE_KEY

from .models import Category
from .serializers import CategorySerializer


CACHE_TIMEOUT = 60 * 60


class CategoryListView(APIView):
    @extend_schema(
        responses=CategorySerializer(many=True),
        description="Active categories with at least one film or series, in display order.",
    )
    def get(self, request):
        categories = cache.get(CATEGORY_LIST_CACHE_KEY)
        if categories is None:
            categories = list(CategorySerializer(Category.objects.available(), many=True).data)
            cache.set(CATEGORY_LIST_CACHE_KEY, categories, CACHE_TIMEOUT)
        return Response(categories)
