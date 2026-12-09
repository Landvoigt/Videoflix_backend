from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework import status
from rest_framework.response import Response

from user.models import User
from user.serializers.auth import (
    AccessTokenSerializer,
    EmailSerializer,
    LoginResponseSerializer,
    LoginSerializer,
    PasswordResetConfirmSerializer,
    RegisterSerializer,
    VerifyEmailSerializer,
)
from user.services.emails import AccountEmail
from user.services.session import RefreshCookie, Session, SessionExpired

from .base import PublicAPIView


class RegisterView(PublicAPIView):
    throttle_scope = "auth"

    @extend_schema(request=RegisterSerializer, responses={201: OpenApiResponse(description="Verification email sent.")})
    def post(self, request):
        serializer = RegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        email, password = serializer.validated_data["email"], serializer.validated_data["password"]

        user = User.objects.filter(email=email).first()
        if user is None:
            user = User.objects.create_user(email=email, password=password, is_active=False)
        if not user.is_active:
            AccountEmail.send_verification(user)
        # Same answer for new and existing emails, so nobody can probe which emails are registered.
        return Response(
            {"detail": "Please check your inbox to confirm your email address."},
            status=status.HTTP_201_CREATED,
        )


class VerifyEmailView(PublicAPIView):
    throttle_scope = "auth"

    @extend_schema(request=VerifyEmailSerializer, responses={200: OpenApiResponse(description="Account activated.")})
    def post(self, request):
        serializer = VerifyEmailSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.validated_data["user"]
        user.is_active = True
        user.save(update_fields=["is_active"])
        return Response({"detail": "Your email address is confirmed. You can log in now."})


class LoginView(PublicAPIView):
    throttle_scope = "auth"

    @extend_schema(request=LoginSerializer, responses={200: LoginResponseSerializer})
    def post(self, request):
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        email, password = serializer.validated_data["email"], serializer.validated_data["password"]

        user = User.objects.filter(email=email).first()
        if user is None:
            User().set_password(password)  # same hashing time as for real users, so no timing leak
            return self.invalid_credentials()
        if not user.check_password(password):
            return self.invalid_credentials()
        if not user.is_active:
            return Response(
                {"detail": "Please confirm your email address first.", "code": "email_not_verified"},
                status=status.HTTP_403_FORBIDDEN,
            )
        return Session.start(user)

    @staticmethod
    def invalid_credentials():
        return Response(
            {"detail": "Invalid email or password.", "code": "invalid_credentials"},
            status=status.HTTP_401_UNAUTHORIZED,
        )


class RefreshView(PublicAPIView):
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


class LogoutView(PublicAPIView):
    @extend_schema(request=None, responses={204: None})
    def post(self, request):
        Session.end(request)
        response = Response(status=status.HTTP_204_NO_CONTENT)
        RefreshCookie.delete(response)
        return response


class PasswordResetView(PublicAPIView):
    throttle_scope = "email"

    @extend_schema(request=EmailSerializer, responses={200: OpenApiResponse(description="Reset email sent if the account exists.")})
    def post(self, request):
        serializer = EmailSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = User.objects.filter(email=serializer.validated_data["email"], is_active=True).first()
        if user is not None:
            AccountEmail.send_password_reset(user)
        return Response({"detail": "If an account with this email exists, we have sent a reset link."})


class PasswordResetConfirmView(PublicAPIView):
    throttle_scope = "auth"

    @extend_schema(request=PasswordResetConfirmSerializer, responses={200: OpenApiResponse(description="Password changed.")})
    def post(self, request):
        serializer = PasswordResetConfirmSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.validated_data["user"]
        user.set_password(serializer.validated_data["password"])
        user.save(update_fields=["password"])
        Session.end_all(user)
        return Response({"detail": "Your password has been changed. You can log in now."})
