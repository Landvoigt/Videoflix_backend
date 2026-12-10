from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.response import Response

from user.serializers.auth import AccessTokenSerializer
from user.services.session import RefreshCookie, Session, SessionExpired
from user.views.base import PublicAPIView


class SessionRefreshView(PublicAPIView):
    @extend_schema(request=None, responses={200: AccessTokenSerializer})
    def post(self, request):
        try:
            return Session.refresh(request)
        except SessionExpired:
            response = Response(
                {"detail": "Session expired. Please log in again.", "code": "session_expired"},
                status=status.HTTP_401_UNAUTHORIZED,
            )
            RefreshCookie.delete(response)
            return response
