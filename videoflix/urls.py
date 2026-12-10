from django.conf import settings
from django.contrib import admin
from django.urls import include, path, re_path
from django.views.static import serve
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

from video.media_views import serve_signed_stream

urlpatterns = [
    path("admin/", admin.site.urls),
    path("django-rq/", include("django_rq.urls")),

    path("api/", include("user.urls")),
    path("api/", include("user_profile.urls")),
    path("api/", include("category.urls")),
    path("api/", include("video.urls")),
    path("api/", include("series.urls")),
    path("api/", include("watchlist.urls")),
    path("api/", include("playback.urls")),
    path("api/contact/", include("contact.urls")),

    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="docs"),
]

if settings.DEBUG:
    urlpatterns += [
        re_path(r"^media/secure/(?P<sig>[\w-]+)/(?P<expires>\d+)/(?P<path>.+)$", serve_signed_stream),
        re_path(r"^media/(?P<path>thumbnails/.+)$", serve, {"document_root": settings.MEDIA_ROOT}),
    ]
