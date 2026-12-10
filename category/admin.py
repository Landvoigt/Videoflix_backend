from django.contrib import admin
from django.db.models import Count

from core.admin import BaseAdmin

from .models import Category


@admin.register(Category)
class CategoryAdmin(BaseAdmin):
    list_display = ("name", "position", "film_count", "series_count")
    list_editable = ("position",)
    search_fields = ("name", "key")
    readonly_fields = ("key",)
    fields = ("name", "position", "key")

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(
            film_total=Count("films", distinct=True), series_total=Count("series", distinct=True)
        )

    @admin.display(description="Films", ordering="film_total")
    def film_count(self, category):
        return category.film_total

    @admin.display(description="Series", ordering="series_total")
    def series_count(self, category):
        return category.series_total
