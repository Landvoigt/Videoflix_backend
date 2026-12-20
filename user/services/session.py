from django.conf import settings
from django.contrib.auth.models import update_last_login
from django.utils import timezone
from rest_framework import status
from rest_framework.exceptions import AuthenticationFailed, ValidationError
from rest_framework.response import Response
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.serializers import TokenRefreshSerializer
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken
from rest_framework_simplejwt.tokens import RefreshToken

from user.models import User
from user.serializers.account import UserSerializer


class SessionExpired(Exception):
    pass


class RefreshCookie:
    NAME = settings.REFRESH_COOKIE["NAME"]
    PATH = settings.REFRESH_COOKIE["PATH"]
    SECURE = settings.REFRESH_COOKIE["SECURE"]
    SAMESITE = settings.REFRESH_COOKIE["SAMESITE"]
    MAX_AGE = int(settings.SIMPLE_JWT["REFRESH_TOKEN_LIFETIME"].total_seconds())

    @classmethod
    def read(cls, request):
        return request.COOKIES.get(cls.NAME, "")

    @classmethod
    def set(cls, response, token):
        response.set_cookie(
            cls.NAME,
            str(token),
            max_age=cls.MAX_AGE,
            path=cls.PATH,
            secure=cls.SECURE,
            httponly=True,
            samesite=cls.SAMESITE,
        )

    @classmethod
    def delete(cls, response):
        response.delete_cookie(cls.NAME, path=cls.PATH, samesite=cls.SAMESITE)


class Session:
    @staticmethod
    def start(user, status_code=status.HTTP_200_OK):
        update_last_login(None, user)
        refresh = RefreshToken.for_user(user)
        response = Response(
            {"access": str(refresh.access_token), "user": UserSerializer(user).data},
            status=status_code,
        )
        RefreshCookie.set(response, refresh)
        return response

    @staticmethod
    def refresh(request):
        serializer = TokenRefreshSerializer(data={"refresh": RefreshCookie.read(request)})
        try:
            serializer.is_valid(raise_exception=True)
        except (AuthenticationFailed, TokenError, ValidationError, User.DoesNotExist) as error:
            raise SessionExpired from error

        response = Response({"access": serializer.validated_data["access"]})
        if "refresh" in serializer.validated_data:
            RefreshCookie.set(response, serializer.validated_data["refresh"])
        return response

    @staticmethod
    def end(request):
        token = RefreshCookie.read(request)
        if token:
            try:
                RefreshToken(token).blacklist()
            except TokenError:
                pass

    @staticmethod
    def end_all(user):
        open_tokens = OutstandingToken.objects.filter(
            user=user, expires_at__gt=timezone.now(), blacklistedtoken__isnull=True
        )
        BlacklistedToken.objects.bulk_create(
            [BlacklistedToken(token=token) for token in open_tokens], ignore_conflicts=True
        )
