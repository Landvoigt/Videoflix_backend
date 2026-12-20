from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework.response import Response

from user.models import User
from user.serializers.auth import EmailVerifyResendSerializer
from user.services.emails import AccountEmail
from user.views.base import PublicAPIView


class EmailVerifyResendView(PublicAPIView):
    throttle_scope = "email"

    @extend_schema(
        request=EmailVerifyResendSerializer,
        responses={200: OpenApiResponse(description="Verification email sent if an unconfirmed account exists.")},
    )
    def post(self, request):
        serializer = EmailVerifyResendSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = User.objects.filter(email=serializer.validated_data["email"], email_verified_at__isnull=True).first()
        if user is not None:
            AccountEmail.send_verification(user)
        # Same answer in every case, so nobody can probe which emails are registered.
        return Response({"detail": "If this email still needs to be confirmed, we have sent a new link."})
