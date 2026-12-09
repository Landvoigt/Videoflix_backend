from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from .serializers import ContactSerializer


class ContactView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_scope = "contact"

    @extend_schema(request=ContactSerializer, responses={202: OpenApiResponse(description="Message received.")})
    def post(self, request):
        serializer = ContactSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response({"detail": "Thank you! Your message has been sent."}, status=status.HTTP_202_ACCEPTED)
