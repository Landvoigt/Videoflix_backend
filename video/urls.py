from rest_framework.routers import SimpleRouter

from .views import VideoViewSet

app_name = "video"

router = SimpleRouter()
router.register("videos", VideoViewSet, basename="video")

urlpatterns = router.urls
