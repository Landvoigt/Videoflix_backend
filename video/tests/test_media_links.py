import base64
import hashlib
import time

import pytest
from django.test import RequestFactory

from video.media_links import sign_stream_url, signature
from video.media_views import serve_signed_stream

KEY = "test-signing-key"


@pytest.fixture(autouse=True)
def signing_key(settings):
    settings.MEDIA_SIGNING_KEY = KEY
    settings.MEDIA_LINK_TTL = 3600


@pytest.fixture
def stream(media_root):
    directory = media_root / "hls" / "movie"
    directory.mkdir(parents=True)
    (directory / "master.m3u8").write_text("#EXTM3U")
    (directory / "720p_000.ts").write_bytes(b"segment")
    return directory


def request(url):
    _, _, _, sig, expires, path = url.split("/", 5)
    return serve_signed_stream(RequestFactory().get(url), sig, expires, path)


def test_signature_matches_nginx_secure_link_md5():
    expected = base64.urlsafe_b64encode(hashlib.md5(f"1700000000hls/movie {KEY}".encode()).digest())
    assert signature("hls/movie", 1700000000) == expected.decode().rstrip("=")


def test_signed_url_expires_after_ttl():
    url = sign_stream_url("/media/hls/movie/master.m3u8")
    expires = int(url.split("/")[4])

    assert url.startswith("/media/secure/") and url.endswith("/hls/movie/master.m3u8")
    assert time.time() + 3600 <= expires <= time.time() + 3600 + 600


def test_one_signature_covers_all_files_of_the_stream(stream):
    url = sign_stream_url("/media/hls/movie/master.m3u8")

    assert request(url).status_code == 200
    assert request(url.replace("master.m3u8", "720p_000.ts")).status_code == 200


def test_other_stream_or_tampered_signature_is_forbidden(stream):
    url = sign_stream_url("/media/hls/movie/master.m3u8")

    assert request(url.replace("hls/movie/", "hls/other/")).status_code == 403
    assert request(url.replace("/secure/", "/secure/x", 1)).status_code == 403


def test_expired_link_is_gone(stream):
    expires = int(time.time()) - 1
    url = f"/media/secure/{signature('hls/movie', expires)}/{expires}/hls/movie/master.m3u8"

    assert request(url).status_code == 410


def test_only_stream_files_can_be_signed():
    with pytest.raises(ValueError):
        sign_stream_url("/media/uploads/movie.mp4")
