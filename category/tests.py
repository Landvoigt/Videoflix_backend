from datetime import timedelta

import pytest
from django.core.exceptions import ValidationError
from django.db import transaction

from category.models import Category
from series.models import Series
from video.models import Episode, Video

CATEGORIES_URL = "/api/categories/"
VIDEOS_URL = "/api/videos/"
SERIES_URL = "/api/series/"


def make_film(title="Film", **kwargs):
    return Video.objects.create(title=title, status=Video.Status.READY, duration=timedelta(minutes=90), **kwargs)


def make_series_with_episode(title="Show"):
    series = Series.objects.create(title=title)
    make_film(f"{title} Pilot", series=series, season_number=1, episode_number=1)
    return series


@pytest.fixture
def comedy(db):
    return Category.objects.create(name="Comedy", position=2)


@pytest.fixture
def horror(db):
    return Category.objects.create(name="Horror", position=1)


@pytest.mark.django_db
class TestCategoryApi:
    def test_lists_only_categories_with_content_in_position_order(self, auth_client, comedy, horror):
        Category.objects.create(name="Empty")
        make_film().categories.add(comedy)
        make_series_with_episode().categories.add(horror)

        assert auth_client.get(CATEGORIES_URL).json() == [
            {"key": "horror", "name": "Horror"},
            {"key": "comedy", "name": "Comedy"},
        ]

    def test_films_and_series_show_their_category_keys(self, auth_client, comedy, horror):
        make_film().categories.add(comedy, horror)
        make_series_with_episode().categories.add(horror)

        assert auth_client.get(VIDEOS_URL).json()[0]["categories"] == ["horror", "comedy"]
        assert auth_client.get(SERIES_URL).json()[0]["categories"] == ["horror"]

    def test_lists_can_be_filtered_by_category(self, auth_client, comedy, horror):
        make_film("Funny").categories.add(comedy)
        make_film("Scary").categories.add(horror)
        make_series_with_episode("Funny Show").categories.add(comedy)
        make_series_with_episode("Other Show")

        assert [v["title"] for v in auth_client.get(VIDEOS_URL, {"category": "comedy"}).json()] == ["Funny"]
        assert [s["title"] for s in auth_client.get(SERIES_URL, {"category": "comedy"}).json()] == ["Funny Show"]

    def test_inactive_category_is_hidden_everywhere(self, auth_client, comedy):
        make_film().categories.add(comedy)
        comedy.active = False
        comedy.save()

        assert auth_client.get(CATEGORIES_URL).json() == []
        assert auth_client.get(VIDEOS_URL).json()[0]["categories"] == []

    def test_assigning_a_category_clears_the_cached_lists(self, auth_client, comedy):
        film = make_film()
        assert auth_client.get(VIDEOS_URL).json()[0]["categories"] == []
        assert auth_client.get(CATEGORIES_URL).json() == []

        film.categories.add(comedy)

        assert auth_client.get(VIDEOS_URL).json()[0]["categories"] == ["comedy"]
        assert auth_client.get(CATEGORIES_URL).json() == [{"key": "comedy", "name": "Comedy"}]

    def test_movie_list_needs_few_queries_however_many_categories(self, auth_client, comedy, horror, django_assert_max_num_queries):
        for number in range(5):
            make_film(f"Film {number}").categories.add(comedy, horror)

        with django_assert_max_num_queries(3):
            auth_client.get(VIDEOS_URL)


@pytest.mark.django_db
class TestOnlyFilmsAndSeries:
    def test_episode_cannot_get_a_category(self, comedy):
        episode = make_series_with_episode().episodes.get()

        with pytest.raises(ValidationError), transaction.atomic():
            episode.categories.add(comedy)
        with pytest.raises(ValidationError), transaction.atomic():
            comedy.films.add(episode)
        assert not comedy.films.exists()

    def test_film_with_categories_cannot_become_an_episode(self, comedy):
        film = make_film()
        film.categories.add(comedy)
        film.series = Series.objects.create(title="Show")
        film.season_number = film.episode_number = 1

        with pytest.raises(ValidationError):
            film.clean()

    def test_admin_film_and_series_forms_have_categories_but_episode_form_not(self, admin_client):
        series = make_series_with_episode()
        film = make_film()
        episode = series.episodes.get()

        assert "categories" in admin_client.get(f"/admin/video/film/{film.pk}/change/").context["adminform"].form.fields
        assert "categories" in admin_client.get(f"/admin/series/series/{series.pk}/change/").context["adminform"].form.fields
        episode_form = admin_client.get(f"/admin/video/episode/{episode.pk}/change/").context["adminform"].form
        assert "categories" not in episode_form.fields
        assert Episode.objects.filter(pk=episode.pk).exists()
