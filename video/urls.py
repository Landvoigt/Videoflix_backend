from rest_framework.routers import SimpleRouter

from .views import SeriesViewSet, VideoViewSet

app_name = "video"

router = SimpleRouter()
router.register("videos", VideoViewSet, basename="video")
router.register("series", SeriesViewSet, basename="series")

urlpatterns = router.urls
