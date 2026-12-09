from rest_framework.permissions import AllowAny
from rest_framework.views import APIView


class PublicAPIView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
