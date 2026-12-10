from rest_framework.routers import SimpleRouter

from .views import ProfileViewSet

app_name = "user_profile"

router = SimpleRouter()
router.register("profiles", ProfileViewSet, basename="profile")

urlpatterns = router.urls
