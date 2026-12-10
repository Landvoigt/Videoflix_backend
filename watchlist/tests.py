import pytest

from video.models import Video
from watchlist.models import WatchlistEntry

PROFILES_URL = "/api/profiles/"


@pytest.fixture
def ready_video(db):
    return Video.objects.create(title="Ready Movie", status=Video.Status.READY)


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
