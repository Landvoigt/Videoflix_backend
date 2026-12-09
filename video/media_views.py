import hmac
import time

from django.conf import settings
from django.http import HttpResponseForbidden, HttpResponseGone, HttpResponseNotFound
from django.views.static import serve

from .media_links import STREAM_PATH, signature


def serve_signed_stream(request, sig, expires, path):
    """Development stand-in for the nginx `secure_link` location."""
    expires = int(expires)
    match = STREAM_PATH.match(path)
    if match is None:
        return HttpResponseNotFound()
    if not hmac.compare_digest(sig, signature(match["directory"], expires)):
        return HttpResponseForbidden()
    if expires < time.time():
        return HttpResponseGone()
    return serve(request, path, document_root=settings.MEDIA_ROOT)
