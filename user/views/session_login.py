from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.response import Response

from user.models import User
from user.serializers.auth import SessionLoginSerializer, SessionSerializer
from user.services.session import Session
from user.views.base import PublicAPIView


class SessionLoginView(PublicAPIView):
    throttle_scope = "auth"

    @extend_schema(request=SessionLoginSerializer, responses={200: SessionSerializer})
    def post(self, request):
        serializer = SessionLoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        login, password = serializer.validated_data["login"], serializer.validated_data["password"]

        user = User.objects.find_by_login(login)
        if user is None:
            User().set_password(password)  # same hashing time as for real users, so no timing leak
            return self.invalid_credentials()
        if not user.check_password(password):
            return self.invalid_credentials()
        if not user.is_email_verified:
            return Response(
                {"detail": "Please confirm your email address first.", "code": "email_not_verified"},
                status=status.HTTP_403_FORBIDDEN,
            )
        if not user.is_active:
            return Response(
                {"detail": "This account has been disabled.", "code": "account_disabled"},
                status=status.HTTP_403_FORBIDDEN,
            )
        return Session.start(user)

    @staticmethod
    def invalid_credentials():
        return Response(
            {"detail": "Invalid login or password.", "code": "invalid_credentials"},
            status=status.HTTP_401_UNAUTHORIZED,
        )
