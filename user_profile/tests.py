from datetime import timedelta

import pytest

from user_profile.models import Profile
from video.models import Video

PROFILES_URL = "/api/profiles/"


def create_profile(client, name="Ada", avatar_id=1):
    return client.post(PROFILES_URL, {"name": name, "avatar_id": avatar_id}, format="json")


@pytest.mark.django_db
class TestProfiles:
    def test_create_and_list_own_profiles(self, auth_client):
        assert create_profile(auth_client).status_code == 201

        response = auth_client.get(PROFILES_URL)

        assert [p["name"] for p in response.json()] == ["Ada"]

    def test_at_most_three_profiles(self, auth_client):
        for name in ("A", "B", "C"):
            assert create_profile(auth_client, name=name).status_code == 201

        response = create_profile(auth_client, name="D")

        assert response.status_code == 400
        assert Profile.objects.count() == 3

    def test_names_are_unique_per_user(self, auth_client):
        create_profile(auth_client)
        assert create_profile(auth_client).status_code == 400

    def test_other_users_profiles_and_everything_below_them_are_invisible(self, auth_client, django_user_model):
        stranger = django_user_model.objects.create_user(email="other@example.com", password="x")
        foreign = Profile.objects.create(user=stranger, name="Other", avatar_id=2)
        video = Video.objects.create(title="Movie", status=Video.Status.READY, duration=timedelta(minutes=90))
        base = f"{PROFILES_URL}{foreign.pk}/"

        assert auth_client.get(PROFILES_URL).json() == []
        requests = [
            ("get", base, None),
            ("patch", base, {"name": "Mine"}),
            ("delete", base, None),
            ("get", f"{base}watchlist/", None),
            ("post", f"{base}watchlist/", {"video_key": video.key}),
            ("delete", f"{base}watchlist/{video.key}/", None),
            ("get", f"{base}continue-watching/", None),
            ("get", f"{base}progress/{video.key}/", None),
            ("put", f"{base}progress/{video.key}/", {"position": 10}),
            ("delete", f"{base}progress/{video.key}/", None),
        ]
        for method, url, data in requests:
            assert getattr(auth_client, method)(url, data, format="json").status_code == 404, (method, url)
        assert Profile.objects.filter(pk=foreign.pk, name="Other").exists()

    def test_rename_and_delete(self, auth_client, profile):
        response = auth_client.patch(f"{PROFILES_URL}{profile.pk}/", {"name": "Grace"}, format="json")
        assert response.json()["name"] == "Grace"

        assert auth_client.delete(f"{PROFILES_URL}{profile.pk}/").status_code == 204
        assert not Profile.objects.exists()
