from datetime import timedelta

import pytest
from django.contrib.auth.models import Group
from rest_framework.test import APIClient

from category.models import Category
from playback.models import WatchProgress
from series.models import Series
from user_profile.models import Profile
from video.models import Video

VIDEOS_URL = "/api/videos/"
SERIES_URL = "/api/series/"
CATEGORIES_URL = "/api/categories/"


def make_film(title="Film", **kwargs):
    return Video.objects.create(title=title, status=Video.Status.READY, duration=timedelta(minutes=90), **kwargs)


def client_for(user):
    client = APIClient()
    client.force_authenticate(user)
    return client


def titles(client, url=VIDEOS_URL):
    return [item["title"] for item in client.get(url).json()]


@pytest.fixture
def stranger(django_user_model):
    return django_user_model.objects.create_user(email="stranger@example.com", password="x")


@pytest.fixture
def staff(django_user_model):
    return django_user_model.objects.create_user(email="staff@example.com", password="x", is_staff=True)


@pytest.mark.django_db
class TestPrivateFilms:
    def test_public_film_is_visible_to_everybody(self, user, stranger):
        make_film("Public")

        assert titles(client_for(user)) == titles(client_for(stranger)) == ["Public"]

    def test_private_film_is_only_visible_to_allowed_users(self, user, stranger):
        film = make_film("Secret", private=True)
        film.users.add(user)

        assert titles(client_for(user)) == ["Secret"]
        assert client_for(user).get(f"{VIDEOS_URL}{film.key}/").status_code == 200
        assert titles(client_for(stranger)) == []
        assert client_for(stranger).get(f"{VIDEOS_URL}{film.key}/").status_code == 404

    def test_private_film_can_be_shared_with_a_group(self, user, stranger):
        family = Group.objects.create(name="Family")
        user.groups.add(family)
        film = make_film("Family Film", private=True)
        film.groups.add(family)

        assert titles(client_for(user)) == ["Family Film"]
        assert titles(client_for(stranger)) == []

    def test_private_without_anybody_is_hidden_but_staff_sees_everything(self, user, staff):
        make_film("Draft", private=True)

        assert titles(client_for(user)) == []
        assert titles(client_for(staff)) == ["Draft"]

    def test_one_cached_list_serves_everybody_without_leaking_access_info(self, user, stranger):
        make_film("Public")
        make_film("Secret", private=True).users.add(user)

        mine = client_for(user).get(VIDEOS_URL).json()
        theirs = client_for(stranger).get(VIDEOS_URL).json()

        assert [v["title"] for v in mine] == ["Secret", "Public"]
        assert [v["title"] for v in theirs] == ["Public"]
        assert all("_access" not in item for item in mine + theirs)

    def test_sharing_later_updates_the_cached_list(self, user):
        film = make_film("Secret", private=True)
        assert titles(client_for(user)) == []

        film.users.add(user)

        assert titles(client_for(user)) == ["Secret"]

    def test_hidden_film_cannot_be_added_watched_or_found_by_category(self, user, profile):
        horror = Category.objects.create(name="Horror")
        film = make_film("Secret", private=True)
        film.categories.add(horror)
        client = client_for(user)
        base = f"/api/profiles/{profile.pk}/"

        assert client.post(f"{base}watchlist/", {"video_key": film.key}, format="json").status_code == 400
        assert client.put(f"{base}progress/{film.key}/", {"position": 10}, format="json").status_code == 404
        assert client.get(CATEGORIES_URL).json() == []

    def test_film_made_private_later_leaves_watchlist_and_continue_watching(self, user, profile):
        film = make_film("Was public")
        client = client_for(user)
        base = f"/api/profiles/{profile.pk}/"
        client.post(f"{base}watchlist/", {"video_key": film.key}, format="json")
        WatchProgress.objects.create(profile=profile, video=film, position=60)

        film.private = True
        film.save()

        assert client.get(f"{base}watchlist/").json() == []
        assert client.get(f"{base}continue-watching/").json() == []


@pytest.mark.django_db
class TestPrivateSeries:
    def test_episodes_follow_their_series(self, user, stranger):
        series = Series.objects.create(title="Secret Show", private=True)
        series.users.add(user)
        episode = make_film("Pilot", series=series, season_number=1, episode_number=1)

        assert titles(client_for(user), SERIES_URL) == ["Secret Show"]
        assert client_for(user).get(f"{VIDEOS_URL}{episode.key}/").status_code == 200
        assert titles(client_for(stranger), SERIES_URL) == []
        assert client_for(stranger).get(f"{SERIES_URL}{series.key}/").status_code == 404
        assert client_for(stranger).get(f"{VIDEOS_URL}{episode.key}/").status_code == 404

    def test_continue_watching_skips_episodes_of_hidden_series(self, user):
        series = Series.objects.create(title="Secret Show", private=True)
        episode = make_film("Pilot", series=series, season_number=1, episode_number=1)
        profile = Profile.objects.create(user=user, name="Ada", avatar_id=1)
        WatchProgress.objects.create(profile=profile, video=episode, position=60)

        assert client_for(user).get(f"/api/profiles/{profile.pk}/continue-watching/").json() == []


@pytest.mark.django_db
def test_admin_shows_access_settings_for_films_and_series_but_not_episodes(admin_client):
    series = Series.objects.create(title="Show")
    film = make_film()
    episode = make_film("Pilot", series=series, season_number=1, episode_number=1)

    def form_fields(url):
        return admin_client.get(url).context["adminform"].form.fields

    assert {"private", "users", "groups"} <= set(form_fields(f"/admin/video/film/{film.pk}/change/"))
    assert {"private", "users", "groups"} <= set(form_fields(f"/admin/series/series/{series.pk}/change/"))
    assert "private" not in form_fields(f"/admin/video/episode/{episode.pk}/change/")
