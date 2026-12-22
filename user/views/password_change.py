from drf_spectacular.utils import extend_schema
from rest_framework.views import APIView

from user.serializers.account import PasswordChangeSerializer
from user.serializers.auth import SessionSerializer
from user.services.session import Session


class PasswordChangeView(APIView):
    throttle_scope = "password"

    @extend_schema(request=PasswordChangeSerializer, responses=SessionSerializer)
    def post(self, request):
        serializer = PasswordChangeSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        user = request.user
        user.set_password(serializer.validated_data["password"])
        user.save(update_fields=["password"])
        Session.end_all(user)
        return Session.start(user)
