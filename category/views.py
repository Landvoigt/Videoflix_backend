from drf_spectacular.utils import extend_schema
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Category
from .serializers import CategorySerializer


class CategoryListView(APIView):
    @extend_schema(
        responses=CategorySerializer(many=True),
        description="Active categories with at least one film or series the user may see, in display order.",
    )
    def get(self, request):
        return Response(CategorySerializer(Category.objects.visible_to(request.user), many=True).data)
