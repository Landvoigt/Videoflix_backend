from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from .models import Category


class CategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = Category
        fields = ["key", "name"]


@extend_schema_field(serializers.ListField(child=serializers.CharField()))
class CategoryKeysField(serializers.ReadOnlyField):
    def __init__(self, **kwargs):
        super().__init__(source="*", **kwargs)

    def to_representation(self, obj):
        if getattr(obj, "is_episode", False):
            return []
        categories = getattr(obj, "active_categories", None)
        if categories is None:
            categories = obj.categories.active()
        return [category.key for category in categories]
