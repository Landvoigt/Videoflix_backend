from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from user.serializers.account import ChangePasswordSerializer, DeleteAccountSerializer, UserSerializer
from user.serializers.auth import LoginResponseSerializer
from user.services.session import RefreshCookie, Session


class MeView(APIView):
    @extend_schema(responses=UserSerializer)
    def get(self, request):
        return Response(UserSerializer(request.user).data)

    @extend_schema(request=UserSerializer, responses=UserSerializer)
    def patch(self, request):
        serializer = UserSerializer(request.user, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)

    @extend_schema(request=DeleteAccountSerializer, responses={204: None})
    def delete(self, request):
        serializer = DeleteAccountSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        Session.end_all(request.user)
        request.user.delete()
        response = Response(status=status.HTTP_204_NO_CONTENT)
        RefreshCookie.delete(response)
        return response


class ChangePasswordView(APIView):
    @extend_schema(request=ChangePasswordSerializer, responses=LoginResponseSerializer)
    def post(self, request):
        serializer = ChangePasswordSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        user = request.user
        user.set_password(serializer.validated_data["password"])
        user.save(update_fields=["password"])
        Session.end_all(user)
        return Session.start(user)
