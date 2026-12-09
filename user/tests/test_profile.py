import pytest

from user.models import Profile, WatchlistEntry
from video.models import Video

PROFILES_URL = "/api/profiles/"


def create_profile(client, name="Ada", avatar_id=1):
    return client.post(PROFILES_URL, {"name": name, "avatar_id": avatar_id}, format="json")


@pytest.fixture
def profile(user):
    return Profile.objects.create(user=user, name="Ada", avatar_id=1)


@pytest.fixture
def ready_video(db):
    return Video.objects.create(title="Ready Movie", status=Video.Status.READY)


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

    def test_other_users_profiles_are_invisible(self, auth_client, django_user_model):
        stranger = django_user_model.objects.create_user(email="other@example.com", password="x")
        foreign = Profile.objects.create(user=stranger, name="Other", avatar_id=2)

        assert auth_client.get(PROFILES_URL).json() == []
        assert auth_client.get(f"{PROFILES_URL}{foreign.pk}/").status_code == 404
        assert auth_client.delete(f"{PROFILES_URL}{foreign.pk}/").status_code == 404

    def test_rename_and_delete(self, auth_client, profile):
        response = auth_client.patch(f"{PROFILES_URL}{profile.pk}/", {"name": "Grace"}, format="json")
        assert response.json()["name"] == "Grace"

        assert auth_client.delete(f"{PROFILES_URL}{profile.pk}/").status_code == 204
        assert not Profile.objects.exists()


@pytest.mark.django_db
class TestWatchlist:
    def test_add_list_and_remove(self, auth_client, profile, ready_video):
        url = f"{PROFILES_URL}{profile.pk}/watchlist/"

        assert auth_client.post(url, {"video_key": ready_video.key}, format="json").status_code == 201
        assert auth_client.post(url, {"video_key": ready_video.key}, format="json").status_code == 200

        videos = auth_client.get(url).json()
        assert [v["key"] for v in videos] == [ready_video.key]
        assert videos[0]["hls_url"].startswith("http://testserver/media/secure/")

        assert auth_client.delete(f"{url}{ready_video.key}/").status_code == 204
        assert not WatchlistEntry.objects.exists()

    def test_only_ready_videos_can_be_added(self, auth_client, profile):
        pending = Video.objects.create(title="Still converting")

        response = auth_client.post(
            f"{PROFILES_URL}{profile.pk}/watchlist/", {"video_key": pending.key}, format="json"
        )

        assert response.status_code == 400
