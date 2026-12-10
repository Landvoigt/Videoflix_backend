from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework.response import Response

from user.models import User
from user.serializers.auth import PasswordResetSerializer
from user.services.emails import AccountEmail
from user.views.base import PublicAPIView


class PasswordResetView(PublicAPIView):
    throttle_scope = "email"

    @extend_schema(request=PasswordResetSerializer, responses={200: OpenApiResponse(description="Reset email sent if the account exists.")})
    def post(self, request):
        serializer = PasswordResetSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = User.objects.filter(email=serializer.validated_data["email"], is_active=True).first()
        if user is not None:
            AccountEmail.send_password_reset(user)
        return Response({"detail": "If an account with this email exists, we have sent a reset link."})
