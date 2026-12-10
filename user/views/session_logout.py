from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.response import Response

from user.services.session import RefreshCookie, Session
from user.views.base import PublicAPIView


class SessionLogoutView(PublicAPIView):
    @extend_schema(request=None, responses={204: None})
    def post(self, request):
        Session.end(request)
        response = Response(status=status.HTTP_204_NO_CONTENT)
        RefreshCookie.delete(response)
        return response
