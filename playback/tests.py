from datetime import timedelta

import pytest

from playback.models import WatchProgress
from series.models import Series
from video.models import Video

PROFILES_URL = "/api/profiles/"


def make_video(title="Movie", minutes=100, **kwargs):
    return Video.objects.create(
        title=title, status=Video.Status.READY, duration=timedelta(minutes=minutes), **kwargs
    )


def save(client, profile, video, position):
    return client.put(f"{PROFILES_URL}{profile.pk}/progress/{video.key}/", {"position": position}, format="json")


def continue_watching(client, profile):
    return client.get(f"{PROFILES_URL}{profile.pk}/continue-watching/").json()


@pytest.mark.django_db
class TestProgress:
    def test_save_read_and_delete(self, auth_client, profile):
        video = make_video()
        url = f"{PROFILES_URL}{profile.pk}/progress/{video.key}/"

        assert auth_client.get(url).status_code == 404
        assert save(auth_client, profile, video, 120).json()["position"] == 120
        assert save(auth_client, profile, video, 240).status_code == 200
        assert auth_client.get(url).json()["position"] == 240
        assert WatchProgress.objects.count() == 1

        assert auth_client.delete(url).status_code == 204
        assert not WatchProgress.objects.exists()

    def test_clearing_the_history_removes_only_this_profile(self, auth_client, profile):
        from user_profile.models import Profile

        other = Profile.objects.create(user=profile.user, name="Ben", avatar_id=2)
        first, second = make_video("One"), make_video("Two")
        for target in (profile, other):
            save(auth_client, target, first, 120)
        save(auth_client, profile, second, 60)

        assert auth_client.delete(f"{PROFILES_URL}{profile.pk}/progress/").status_code == 204
        assert list(WatchProgress.objects.values_list("profile", flat=True)) == [other.pk]
        assert continue_watching(auth_client, profile) == []

    def test_clearing_someone_elses_history_is_not_found(self, auth_client, django_user_model):
        from user_profile.models import Profile

        stranger = django_user_model.objects.create_user(email="s@example.com", username="stranger", password="x-Secret-9")
        foreign = Profile.objects.create(user=stranger, name="Other", avatar_id=2)
        WatchProgress.objects.create(profile=foreign, video=make_video(), position=10)

        assert auth_client.delete(f"{PROFILES_URL}{foreign.pk}/progress/").status_code == 404
        assert WatchProgress.objects.count() == 1

    def test_near_the_end_counts_as_completed(self, auth_client, profile):
        video = make_video(minutes=100)

        assert save(auth_client, profile, video, 96 * 60).json()["completed"] is True

    def test_position_is_capped_at_duration(self, auth_client, profile):
        video = make_video(minutes=1)

        assert save(auth_client, profile, video, 999).json()["position"] == 60

    def test_rejects_impossible_position_and_unknown_video(self, auth_client, profile):
        video = make_video()

        assert save(auth_client, profile, video, -1).status_code == 400
        assert save(auth_client, profile, video, 10**12).status_code == 400
        missing = Video(key="missing")
        assert save(auth_client, profile, missing, 10).status_code == 404


@pytest.mark.django_db
class TestContinueWatching:
    def test_lists_unfinished_videos_most_recent_first(self, auth_client, profile):
        first, second, finished = make_video("First"), make_video("Second"), make_video("Finished")
        save(auth_client, profile, first, 60)
        save(auth_client, profile, finished, 100 * 60)
        save(auth_client, profile, second, 30)

        items = continue_watching(auth_client, profile)

        assert [(i["video"]["title"], i["position"]) for i in items] == [("Second", 30), ("First", 60)]
        assert items[0]["video"]["hls_url"].startswith("http://testserver/media/secure/")

    def test_series_shows_only_latest_episode(self, auth_client, profile):
        series = Series.objects.create(title="Show")
        e1 = make_video("E1", series=series, season_number=1, episode_number=1)
        e2 = make_video("E2", series=series, season_number=1, episode_number=2)
        save(auth_client, profile, e1, 300)
        save(auth_client, profile, e2, 200)

        assert [i["video"]["key"] for i in continue_watching(auth_client, profile)] == [e2.key]

    def test_finished_episode_is_replaced_by_the_next_one(self, auth_client, profile):
        series = Series.objects.create(title="Show")
        last_of_s1 = make_video("E2", series=series, season_number=1, episode_number=2)
        first_of_s2 = make_video("S2E1", series=series, season_number=2, episode_number=1)
        save(auth_client, profile, last_of_s1, 100 * 60)

        items = continue_watching(auth_client, profile)

        assert [(i["video"]["key"], i["position"]) for i in items] == [(first_of_s2.key, 0)]

    def test_series_disappears_after_the_last_episode(self, auth_client, profile):
        series = Series.objects.create(title="Show")
        finale = make_video("Finale", series=series, season_number=1, episode_number=1)
        save(auth_client, profile, finale, 100 * 60)

        assert continue_watching(auth_client, profile) == []
