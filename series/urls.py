from rest_framework.routers import SimpleRouter

from .views import SeriesViewSet

app_name = "series"

router = SimpleRouter()
router.register("series", SeriesViewSet, basename="series")

urlpatterns = router.urls
