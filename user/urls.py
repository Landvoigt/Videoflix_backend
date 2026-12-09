from django.urls import path
from rest_framework.routers import SimpleRouter

from .views import account, auth
from .views.profile import ProfileViewSet

app_name = "user"

router = SimpleRouter()
router.register("profiles", ProfileViewSet, basename="profile")

urlpatterns = [
    path("auth/register/", auth.RegisterView.as_view(), name="register"),
    path("auth/verify-email/", auth.VerifyEmailView.as_view(), name="verify-email"),
    path("auth/login/", auth.LoginView.as_view(), name="login"),
    path("auth/refresh/", auth.RefreshView.as_view(), name="refresh"),
    path("auth/logout/", auth.LogoutView.as_view(), name="logout"),
    path("auth/password-reset/", auth.PasswordResetView.as_view(), name="password-reset"),
    path("auth/password-reset/confirm/", auth.PasswordResetConfirmView.as_view(), name="password-reset-confirm"),
    path("user/me/", account.MeView.as_view(), name="me"),
    path("user/me/password/", account.ChangePasswordView.as_view(), name="change-password"),
    *router.urls,
]
