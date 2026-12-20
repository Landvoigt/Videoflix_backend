from datetime import timedelta

import pytest
from django.core.exceptions import ValidationError
from django.db.models import ProtectedError

from series.models import Series
from video.models import Video

SERIES_URL = "/api/series/"
VIDEOS_URL = "/api/videos/"


def make_episode(series, season, episode, status=Video.Status.READY, **kwargs):
    return Video.objects.create(
        title=f"Episode {episode}", series=series, season_number=season, episode_number=episode,
        status=status, duration=timedelta(minutes=40), **kwargs,
    )


@pytest.fixture
def series(db):
    return Series.objects.create(title="Dark Waters", release_year=2024)


@pytest.mark.django_db
class TestSeriesModel:
    def test_episode_key_contains_season_and_number(self, series):
        assert make_episode(series, 1, 2).key == "dark-waters-s01e02"

    def test_episode_key_of_a_long_series_keeps_season_and_number(self, db):
        series = Series.objects.create(title="x" * 120)
        keys = [make_episode(series, 1, number).key for number in (1, 2)]

        assert [key[-7:] for key in keys] == ["-s01e01", "-s01e02"]
        assert max(map(len, keys)) <= 70

    def test_episode_needs_season_and_number(self, series):
        video = Video(title="Half", series=series, season_number=1)

        with pytest.raises(ValidationError):
            video.clean()

    def test_series_with_episodes_cannot_be_deleted(self, series):
        make_episode(series, 1, 1)

        with pytest.raises(ProtectedError):
            series.delete()


@pytest.mark.django_db
class TestSeriesApi:
    def test_lists_only_series_with_ready_episodes(self, auth_client, series):
        make_episode(series, 1, 1)
        make_episode(series, 2, 1)
        make_episode(series, 2, 2, status=Video.Status.PROCESSING)
        Series.objects.create(title="Empty")

        response = auth_client.get(SERIES_URL).json()

        assert [(s["key"], s["season_count"], s["episode_count"]) for s in response] == [("dark-waters", 2, 2)]

    def test_detail_lists_episodes_in_order(self, auth_client, series, django_assert_max_num_queries):
        make_episode(series, 2, 1)
        make_episode(series, 1, 2)
        make_episode(series, 1, 1)

        with django_assert_max_num_queries(3):
            response = auth_client.get(f"{SERIES_URL}{series.key}/").json()

        assert [(e["season_number"], e["episode_number"]) for e in response["episodes"]] == [(1, 1), (1, 2), (2, 1)]
        assert response["episodes"][0]["series"] == "dark-waters"
        assert response["episodes"][0]["hls_url"].endswith("/hls/dark-waters-s01e01/master.m3u8")

    def test_episodes_are_not_in_the_movie_list_but_playable_by_key(self, auth_client, series):
        episode = make_episode(series, 1, 1)
        Video.objects.create(title="A Movie", status=Video.Status.READY)

        assert [v["title"] for v in auth_client.get(VIDEOS_URL).json()] == ["A Movie"]
        detail = auth_client.get(f"{VIDEOS_URL}{episode.key}/").json()
        assert (detail["series"], detail["season_number"], detail["episode_number"]) == ("dark-waters", 1, 1)

    def test_series_list_cache_is_invalidated_by_new_episode(self, auth_client, series):
        assert auth_client.get(SERIES_URL).json() == []

        make_episode(series, 1, 1)

        assert len(auth_client.get(SERIES_URL).json()) == 1


@pytest.mark.django_db
def test_series_without_thumbnail_uses_first_episode(auth_client, series):
    make_episode(series, 2, 1, thumbnail="thumbnails/generated/late.jpg")
    make_episode(series, 1, 1, thumbnail="thumbnails/generated/first.jpg")

    response = auth_client.get(f"{SERIES_URL}{series.key}/").json()

    assert response["thumbnail_url"].startswith("http://testserver/media/thumbnails/generated/first.jpg?v=")
