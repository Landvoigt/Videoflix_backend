from django.urls import path

from . import views

app_name = "user"

urlpatterns = [
    path("auth/register/", views.UserRegisterView.as_view(), name="user-register"),
    path("auth/verify-email/", views.EmailVerifyView.as_view(), name="email-verify"),
    path("auth/verify-email/resend/", views.EmailVerifyResendView.as_view(), name="email-verify-resend"),
    path("auth/login/", views.SessionLoginView.as_view(), name="session-login"),
    path("auth/refresh/", views.SessionRefreshView.as_view(), name="session-refresh"),
    path("auth/logout/", views.SessionLogoutView.as_view(), name="session-logout"),
    path("auth/password-reset/", views.PasswordResetView.as_view(), name="password-reset"),
    path("auth/password-reset/confirm/", views.PasswordResetConfirmView.as_view(), name="password-reset-confirm"),
    path("user/account/", views.UserAccountView.as_view(), name="user-account"),
    path("user/account/password/", views.PasswordChangeView.as_view(), name="password-change"),
]
