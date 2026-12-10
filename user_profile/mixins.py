from django.shortcuts import get_object_or_404

from .models import Profile


class ProfileScopedMixin:
    """For views under /profiles/<profile_id>/: only the logged-in user's own profiles are found."""

    def get_profile(self):
        return get_object_or_404(Profile.objects.active(), pk=self.kwargs["profile_id"], user=self.request.user)
