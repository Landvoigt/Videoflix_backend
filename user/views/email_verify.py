from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework.response import Response

from user.serializers.auth import EmailVerifySerializer
from user.views.base import PublicAPIView


class EmailVerifyView(PublicAPIView):
    throttle_scope = "auth"

    @extend_schema(request=EmailVerifySerializer, responses={200: OpenApiResponse(description="Account activated.")})
    def post(self, request):
        serializer = EmailVerifySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.validated_data["user"]
        user.is_active = True
        user.save(update_fields=["is_active"])
        return Response({"detail": "Your email address is confirmed. You can log in now."})
