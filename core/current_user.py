from contextvars import ContextVar


_current_request = ContextVar("current_request", default=None)


class CurrentRequestMiddleware:
    """Remembers the request so models can record who saved them (admin session or API token)."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        token = _current_request.set(request)
        try:
            return self.get_response(request)
        finally:
            _current_request.reset(token)


def get_current_user():
    request = _current_request.get()
    user = getattr(request, "user", None)
    return user if user is not None and user.is_authenticated else None
