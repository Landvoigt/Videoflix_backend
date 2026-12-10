import django_rq
import pytest
from django.core.cache import cache
from django.utils import timezone
from rest_framework.test import APIClient


PASSWORD = "Str0ng-Passw0rd!"


@pytest.fixture(autouse=True)
def isolated_cache(settings):
    """Tests must not touch the real Redis cache (throttling counters, cached video list)."""
    settings.CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
    cache.clear()


@pytest.fixture(autouse=True)
def run_jobs_inline(monkeypatch):
    """Background jobs run immediately in tests, without Redis or a worker."""

    def enqueue(func, *args, job_timeout=None, retry=None, **kwargs):
        return func(*args, **kwargs)

    monkeypatch.setattr(django_rq, "enqueue", enqueue)


@pytest.fixture(autouse=True)
def media_root(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    return tmp_path


@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def user(db, django_user_model):
    return django_user_model.objects.create_user(
        email="viewer@example.com", username="viewer", password=PASSWORD, email_verified_at=timezone.now()
    )


@pytest.fixture
def auth_client(api_client, user):
    api_client.force_authenticate(user)
    return api_client


@pytest.fixture
def profile(user):
    from user_profile.models import Profile

    return Profile.objects.create(user=user, name="Ada", avatar_id=1)
