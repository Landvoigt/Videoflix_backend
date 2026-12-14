from django.db import IntegrityError, transaction
from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework import status
from rest_framework.response import Response

from user.models import User
from user.serializers.auth import UserRegisterSerializer
from user.services.emails import AccountEmail
from user.views.base import PublicAPIView


class UserRegisterView(PublicAPIView):
    throttle_scope = "auth"

    @extend_schema(request=UserRegisterSerializer, responses={201: OpenApiResponse(description="Verification email sent.")})
    def post(self, request):
        serializer = UserRegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        user = User.objects.filter(email=data["email"]).first()
        if user is None:
            try:
                with transaction.atomic():
                    user = User.objects.create_user(
                        email=data["email"], username=data["username"], password=data["password"], is_active=False
                    )
            except IntegrityError:
                return Response({"username": ["This username is already taken."]}, status=status.HTTP_400_BAD_REQUEST)
        else:
            User().set_password(data["password"])  # same hashing time as for a new account, so no timing leak
        if not user.is_email_verified:
            AccountEmail.send_verification(user)
        # Same answer for new and existing emails, so nobody can probe which emails are registered.
        return Response(
            {"detail": "Please check your inbox to confirm your email address."},
            status=status.HTTP_201_CREATED,
        )
