import re

import pytest
from django.conf import settings
from django.contrib.auth import get_user_model

from conftest import PASSWORD

User = get_user_model()

REGISTER_URL = "/api/auth/register/"
VERIFY_URL = "/api/auth/verify-email/"
LOGIN_URL = "/api/auth/login/"
REFRESH_URL = "/api/auth/refresh/"
LOGOUT_URL = "/api/auth/logout/"
RESET_URL = "/api/auth/password-reset/"
RESET_CONFIRM_URL = "/api/auth/password-reset/confirm/"
ME_URL = "/api/user/me/"
CHANGE_PASSWORD_URL = "/api/user/me/password/"
COOKIE = settings.REFRESH_COOKIE["NAME"]


def link_params(email):
    match = re.search(r"uid=([\w-]+)&token=([\w-]+)", email.body)
    return {"uid": match.group(1), "token": match.group(2)}


def login(client, email="viewer@example.com", password=PASSWORD):
    return client.post(LOGIN_URL, {"email": email, "password": password}, format="json")


@pytest.mark.django_db
class TestRegistration:
    def test_creates_inactive_user_and_sends_verification_link(self, api_client, mailoutbox):
        response = api_client.post(REGISTER_URL, {"email": "New@Example.com", "password": PASSWORD}, format="json")

        assert response.status_code == 201
        user = User.objects.get(email="new@example.com")
        assert not user.is_active
        assert len(mailoutbox) == 1
        assert "verify-email?uid=" in mailoutbox[0].body

    def test_existing_email_gets_same_answer_without_new_user(self, api_client, user, mailoutbox):
        response = api_client.post(REGISTER_URL, {"email": user.email, "password": PASSWORD}, format="json")

        assert response.status_code == 201
        assert User.objects.count() == 1
        assert mailoutbox == []

    def test_rejects_weak_password(self, api_client):
        response = api_client.post(REGISTER_URL, {"email": "new@example.com", "password": "12345678"}, format="json")

        assert response.status_code == 400
        assert "password" in response.json()

    def test_verification_link_activates_once(self, api_client, mailoutbox):
        api_client.post(REGISTER_URL, {"email": "new@example.com", "password": PASSWORD}, format="json")
        params = link_params(mailoutbox[0])

        assert api_client.post(VERIFY_URL, params, format="json").status_code == 200
        assert User.objects.get(email="new@example.com").is_active
        assert api_client.post(VERIFY_URL, params, format="json").status_code == 400

    def test_verification_rejects_tampered_token(self, api_client, mailoutbox):
        api_client.post(REGISTER_URL, {"email": "new@example.com", "password": PASSWORD}, format="json")
        params = {**link_params(mailoutbox[0]), "token": "abc-123"}

        assert api_client.post(VERIFY_URL, params, format="json").status_code == 400


@pytest.mark.django_db
class TestLogin:
    def test_returns_access_token_and_sets_httponly_refresh_cookie(self, api_client, user):
        response = login(api_client)

        assert response.status_code == 200
        assert response.json()["user"]["email"] == user.email
        cookie = response.cookies[COOKIE]
        assert cookie["httponly"]
        assert cookie["path"] == "/api/auth/"
        assert "refresh" not in response.json()

    def test_access_token_authenticates_requests(self, api_client, user):
        access = login(api_client).json()["access"]
        api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")

        assert api_client.get(ME_URL).json()["email"] == user.email

    def test_email_is_case_insensitive(self, api_client, user):
        assert login(api_client, email="VIEWER@example.com").status_code == 200

    @pytest.mark.parametrize("email, password", [("viewer@example.com", "wrong"), ("nobody@example.com", PASSWORD)])
    def test_wrong_credentials_give_one_generic_error(self, api_client, user, email, password):
        response = login(api_client, email=email, password=password)

        assert response.status_code == 401
        assert response.json()["code"] == "invalid_credentials"

    def test_unverified_user_is_told_to_confirm_email(self, api_client, user):
        user.is_active = False
        user.save()

        response = login(api_client)

        assert response.status_code == 403
        assert response.json()["code"] == "email_not_verified"

    def test_protected_endpoint_requires_token(self, api_client):
        assert api_client.get(ME_URL).status_code == 401


@pytest.mark.django_db
class TestRefreshAndLogout:
    def test_refresh_rotates_token_and_old_one_stops_working(self, api_client, user):
        old_refresh = login(api_client).cookies[COOKIE].value

        response = api_client.post(REFRESH_URL)
        assert response.status_code == 200
        assert response.json()["access"]
        assert response.cookies[COOKIE].value != old_refresh

        api_client.cookies[COOKIE] = old_refresh
        assert api_client.post(REFRESH_URL).status_code == 401

    def test_refresh_without_cookie_fails(self, api_client):
        response = api_client.post(REFRESH_URL)

        assert response.status_code == 401
        assert response.json()["code"] == "session_expired"

    def test_logout_invalidates_refresh_token(self, api_client, user):
        refresh = login(api_client).cookies[COOKIE].value

        assert api_client.post(LOGOUT_URL).status_code == 204

        api_client.cookies[COOKIE] = refresh
        assert api_client.post(REFRESH_URL).status_code == 401


@pytest.mark.django_db
class TestPasswordReset:
    def test_unknown_email_gets_same_answer_without_email(self, api_client, mailoutbox):
        response = api_client.post(RESET_URL, {"email": "nobody@example.com"}, format="json")

        assert response.status_code == 200
        assert mailoutbox == []

    def test_reset_link_sets_new_password_and_logs_out_everywhere(self, api_client, user, mailoutbox):
        old_refresh = login(api_client).cookies[COOKIE].value
        api_client.post(RESET_URL, {"email": user.email}, format="json")
        params = link_params(mailoutbox[0])

        response = api_client.post(RESET_CONFIRM_URL, {**params, "password": "N3w-Secret-Pass!"}, format="json")

        assert response.status_code == 200
        assert login(api_client, password="N3w-Secret-Pass!").status_code == 200
        api_client.cookies[COOKIE] = old_refresh
        assert api_client.post(REFRESH_URL).status_code == 401
        # the link works only once (the token depends on the password)
        response = api_client.post(RESET_CONFIRM_URL, {**params, "password": "An0ther-Pass!"}, format="json")
        assert response.status_code == 400


@pytest.mark.django_db
class TestMe:
    def test_update_name(self, auth_client):
        response = auth_client.patch(ME_URL, {"first_name": "Ada", "email": "hacker@example.com"}, format="json")

        assert response.status_code == 200
        assert response.json()["first_name"] == "Ada"
        assert response.json()["email"] == "viewer@example.com"  # read-only

    def test_change_password_requires_current_password(self, auth_client):
        response = auth_client.post(
            CHANGE_PASSWORD_URL, {"current_password": "wrong", "password": "N3w-Secret-Pass!"}, format="json"
        )
        assert response.status_code == 400

    def test_change_password_logs_out_other_sessions(self, api_client, user):
        other_device_refresh = login(api_client).cookies[COOKIE].value
        api_client.force_authenticate(user)

        response = api_client.post(
            CHANGE_PASSWORD_URL, {"current_password": PASSWORD, "password": "N3w-Secret-Pass!"}, format="json"
        )

        assert response.status_code == 200
        assert response.json()["access"]
        new_refresh = response.cookies[COOKIE].value
        api_client.cookies[COOKIE] = other_device_refresh
        assert api_client.post(REFRESH_URL).status_code == 401
        api_client.cookies[COOKIE] = new_refresh
        assert api_client.post(REFRESH_URL).status_code == 200

    def test_delete_account_requires_password(self, auth_client, user):
        assert auth_client.delete(ME_URL, {"password": "wrong"}, format="json").status_code == 400
        assert auth_client.delete(ME_URL, {"password": PASSWORD}, format="json").status_code == 204
        assert not User.objects.filter(pk=user.pk).exists()


@pytest.mark.django_db
class TestCleanup:
    def test_deletes_only_old_unverified_accounts(self, user):
        from datetime import timedelta

        from django.utils import timezone

        from user.tasks import delete_unverified_accounts

        old = User.objects.create_user(email="old@example.com", password=PASSWORD, is_active=False)
        fresh = User.objects.create_user(email="fresh@example.com", password=PASSWORD, is_active=False)
        User.objects.filter(pk=old.pk).update(date_joined=timezone.now() - timedelta(days=8))

        delete_unverified_accounts()

        assert set(User.objects.values_list("email", flat=True)) == {user.email, fresh.email}
