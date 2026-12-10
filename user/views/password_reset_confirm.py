from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework.response import Response

from user.serializers.auth import PasswordResetConfirmSerializer
from user.services.session import Session
from user.views.base import PublicAPIView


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
