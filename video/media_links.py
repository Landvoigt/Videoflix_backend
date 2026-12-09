import base64
import hashlib
import math
import re
import time

from django.conf import settings


SIGNED_PREFIX = "secure"
EXPIRY_STEP = 10 * 60
STREAM_PATH = re.compile(r"^(?P<directory>hls/[\w-]+)/(?P<file>[\w-]+\.(?:m3u8|ts))$")


def signature(directory, expires):
    """Same value as nginx: secure_link_md5 "$expires$directory $key", base64url without padding."""
    digest = hashlib.md5(f"{expires}{directory} {settings.MEDIA_SIGNING_KEY}".encode()).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode()


def sign_stream_url(url):
    path = url.removeprefix(settings.MEDIA_URL)
    match = STREAM_PATH.match(path)
    if match is None:
        raise ValueError(f"Not a stream path: {url}")
    expires = math.ceil((time.time() + settings.MEDIA_LINK_TTL) / EXPIRY_STEP) * EXPIRY_STEP
    return f"{settings.MEDIA_URL}{SIGNED_PREFIX}/{signature(match['directory'], expires)}/{expires}/{path}"

