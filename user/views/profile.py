from rest_framework import viewsets

from user.models import Profile
from user.serializers.profile import ProfileSerializer

from .progress import WatchProgressMixin
from .watchlist import WatchlistMixin


class ProfileViewSet(WatchlistMixin, WatchProgressMixin, viewsets.ModelViewSet):
    serializer_class = ProfileSerializer
    http_method_names = ["get", "post", "put", "patch", "delete", "head", "options"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Profile.objects.none()
        return Profile.objects.filter(user=self.request.user)

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)
