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
