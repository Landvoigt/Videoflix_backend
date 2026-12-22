from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from user.serializers.account import UserAccountDeleteSerializer, UserSerializer
from user.services.session import RefreshCookie, Session


class UserAccountView(APIView):
    def get_throttles(self):
        # Deleting checks the password, so it shares the strict limit of the password change.
        self.throttle_scope = "password" if self.request.method == "DELETE" else None
        return super().get_throttles()

    @extend_schema(responses=UserSerializer)
    def get(self, request):
        return Response(UserSerializer(request.user).data)

    @extend_schema(request=UserSerializer, responses=UserSerializer)
    def patch(self, request):
        serializer = UserSerializer(request.user, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)

    @extend_schema(request=UserAccountDeleteSerializer, responses={204: None})
    def delete(self, request):
        serializer = UserAccountDeleteSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        Session.end_all(request.user)
        request.user.delete()
        response = Response(status=status.HTTP_204_NO_CONTENT)
        RefreshCookie.delete(response)
        return response
