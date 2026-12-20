from datetime import date, timedelta

import pytest
from django.contrib import admin
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.db import transaction

from core.cache import MOVIE_LIST_CACHE_KEY
from core.models import validate_not_in_future
from playback.models import WatchProgress
from series.models import Series
from user_profile.models import Profile
from video.models import Episode, Film, Video
from watchlist.models import WatchlistEntry

PROFILES_URL = "/api/profiles/"

PROTECTED_URLS = [
    "/api/user/account/",
    "/api/user/account/password/",
    "/api/profiles/",
    "/api/profiles/1/watchlist/",
    "/api/profiles/1/continue-watching/",
    "/api/profiles/1/progress/some-video/",
    "/api/videos/",
    "/api/videos/some-video/",
    "/api/series/",
    "/api/series/some-series/",
    "/api/categories/",
]


def make_video(title="Movie", **kwargs):
    return Video.objects.create(title=title, status=Video.Status.READY, duration=timedelta(minutes=90), **kwargs)


@pytest.mark.django_db
class TestAudit:
    def test_api_records_who_created_and_changed(self, auth_client, user):
        profile_id = auth_client.post(PROFILES_URL, {"name": "Ada", "avatar_id": 1}, format="json").json()["id"]
        auth_client.patch(f"{PROFILES_URL}{profile_id}/", {"name": "Grace"}, format="json")

        profile = Profile.objects.get(pk=profile_id)
        assert profile.created_by == user and profile.updated_by == user

    def test_admin_records_the_admin_user(self, admin_client, admin_user):
        admin_client.post("/admin/series/series/add/", {
            "title": "Show", "description": "", "age_rating": 0, "active": "on",
            "episodes-TOTAL_FORMS": 0, "episodes-INITIAL_FORMS": 0,
        })

        series = Series.objects.get(title="Show")
        assert series.created_by == admin_user and series.updated_by == admin_user

    def test_saves_outside_a_request_have_no_user(self):
        video = make_video()

        assert video.created_by is None and video.updated_by is None

    def test_partial_save_still_updates_timestamp_and_user(self, admin_client, admin_user):
        video = make_video()
        before = video.updated_at

        admin_client.post("/admin/video/film/", {"action": "deactivate", "_selected_action": [video.pk]})

        video.refresh_from_db()
        assert not video.active
        assert video.updated_at > before
        assert video.updated_by == admin_user


@pytest.mark.django_db
class TestInactiveIsHidden:
    def test_inactive_film_is_not_listed_or_playable(self, auth_client):
        film = make_video(active=False)

        assert auth_client.get("/api/videos/").json() == []
        assert auth_client.get(f"/api/videos/{film.key}/").status_code == 404

    def test_deactivating_in_admin_clears_the_cached_list(self, auth_client, admin_client):
        film = make_video()
        assert len(auth_client.get("/api/videos/").json()) == 1
        assert cache.get(MOVIE_LIST_CACHE_KEY) is not None

        admin_client.post("/admin/video/film/", {"action": "deactivate", "_selected_action": [film.pk]})

        assert auth_client.get("/api/videos/").json() == []

    def test_inactive_series_hides_series_and_its_episodes(self, auth_client):
        series = Series.objects.create(title="Show", active=False)
        episode = make_video("Pilot", series=series, season_number=1, episode_number=1)

        assert auth_client.get("/api/series/").json() == []
        assert auth_client.get(f"/api/series/{series.key}/").status_code == 404
        assert auth_client.get(f"/api/videos/{episode.key}/").status_code == 404

    def test_inactive_episode_is_left_out_of_its_series(self, auth_client):
        series = Series.objects.create(title="Show")
        make_video("Pilot", series=series, season_number=1, episode_number=1)
        make_video("Hidden", series=series, season_number=1, episode_number=2, active=False)

        episodes = auth_client.get(f"/api/series/{series.key}/").json()["episodes"]

        assert [e["title"] for e in episodes] == ["Pilot"]

    def test_inactive_profile_is_hidden_and_does_not_count(self, auth_client, user):
        hidden = Profile.objects.create(user=user, name="Hidden", avatar_id=1, active=False)
        for name in ("A", "B", "C"):
            Profile.objects.create(user=user, name=name, avatar_id=1)

        assert [p["name"] for p in auth_client.get(PROFILES_URL).json()] == ["A", "B", "C"]
        assert auth_client.get(f"{PROFILES_URL}{hidden.pk}/watchlist/").status_code == 404

    def test_inactive_watchlist_entry_is_hidden_and_readding_shows_it_again(self, auth_client, profile):
        video = make_video()
        WatchlistEntry.objects.create(profile=profile, video=video, active=False)
        url = f"{PROFILES_URL}{profile.pk}/watchlist/"

        assert auth_client.get(url).json() == []
        assert auth_client.post(url, {"video_key": video.key}, format="json").status_code == 201
        assert [v["key"] for v in auth_client.get(url).json()] == [video.key]

    def test_inactive_progress_is_not_in_continue_watching(self, auth_client, profile):
        video = make_video()
        WatchProgress.objects.create(profile=profile, video=video, position=60, active=False)

        assert auth_client.get(f"{PROFILES_URL}{profile.pk}/continue-watching/").json() == []
        assert auth_client.get(f"{PROFILES_URL}{profile.pk}/progress/{video.key}/").status_code == 404

    def test_every_admin_offers_active_filter_and_bulk_actions(self, rf, admin_user):
        request = rf.get("/admin/")
        request.user = admin_user
        for model in (Film, Episode, Series, Profile, WatchlistEntry, WatchProgress):
            model_admin = admin.site._registry[model]
            assert {"activate", "deactivate"} <= set(model_admin.get_actions(request)), model
            assert "active" in model_admin.get_list_filter(request), model
            assert "active" in model_admin.get_list_display(request), model


@pytest.mark.django_db
@pytest.mark.parametrize("url", PROTECTED_URLS)
def test_every_api_endpoint_needs_a_login(api_client, url):
    assert api_client.get(url).status_code == 401


def test_release_year_must_not_be_in_the_future():
    validate_not_in_future(date.today().year)
    with pytest.raises(ValidationError):
        validate_not_in_future(date.today().year + 1)


@pytest.mark.django_db(transaction=True)
def test_catalog_cached_by_another_request_during_a_change_is_dropped_after_the_commit(auth_client):
    video = Video.objects.create(title="Old", status=Video.Status.READY)
    outdated = [{"title": "Old", "categories": [], "_access": None}]

    with transaction.atomic():
        video.title = "New"
        video.save()
        cache.set(MOVIE_LIST_CACHE_KEY, outdated)  # somebody else asked before the commit

    assert [item["title"] for item in auth_client.get("/api/videos/").json()] == ["New"]
