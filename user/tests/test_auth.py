import re
from datetime import timedelta
from unittest.mock import patch

import pytest
from django.conf import settings
from django.contrib.auth import get_user_model
from django.utils import timezone

from conftest import PASSWORD
from user.tasks import delete_unverified_accounts

User = get_user_model()

REGISTER_URL = "/api/auth/register/"
VERIFY_URL = "/api/auth/verify-email/"
RESEND_URL = "/api/auth/verify-email/resend/"
LOGIN_URL = "/api/auth/login/"
REFRESH_URL = "/api/auth/refresh/"
LOGOUT_URL = "/api/auth/logout/"
RESET_URL = "/api/auth/password-reset/"
RESET_CONFIRM_URL = "/api/auth/password-reset/confirm/"
ACCOUNT_URL = "/api/user/account/"
PASSWORD_CHANGE_URL = "/api/user/account/password/"
COOKIE = settings.REFRESH_COOKIE["NAME"]


def link_params(email):
    match = re.search(r"uid=([\w-]+)&token=([\w-]+)", email.body)
    return {"uid": match.group(1), "token": match.group(2)}


def login(client, login="viewer@example.com", password=PASSWORD):
    return client.post(LOGIN_URL, {"login": login, "password": password}, format="json")


@pytest.mark.django_db
class TestRegistration:
    def test_creates_inactive_user_and_sends_verification_link(self, api_client, mailoutbox):
        response = api_client.post(REGISTER_URL, {"email": "New@Example.com", "username": "newviewer", "password": PASSWORD}, format="json")

        assert response.status_code == 201
        user = User.objects.get(email="new@example.com")
        assert not user.is_active
        assert len(mailoutbox) == 1
        assert "verify-email?uid=" in mailoutbox[0].body

    def test_existing_email_gets_same_answer_without_new_user(self, api_client, user, mailoutbox):
        response = api_client.post(REGISTER_URL, {"email": user.email, "username": "newviewer", "password": PASSWORD}, format="json")

        assert response.status_code == 201
        assert User.objects.count() == 1
        assert mailoutbox == []

    def test_existing_email_takes_as_long_as_a_new_one(self, api_client, user):
        # A new account hashes the password; without the same work an existing email would answer faster.
        with patch.object(User, "set_password", autospec=True) as hashing:
            api_client.post(REGISTER_URL, {"email": user.email, "username": "newviewer", "password": PASSWORD}, format="json")

        hashing.assert_called_once()

    def test_rejects_weak_password(self, api_client):
        response = api_client.post(REGISTER_URL, {"email": "new@example.com", "username": "newviewer", "password": "12345678"}, format="json")

        assert response.status_code == 400
        assert "password" in response.json()

    def test_verification_link_activates_once(self, api_client, mailoutbox):
        api_client.post(REGISTER_URL, {"email": "new@example.com", "username": "newviewer", "password": PASSWORD}, format="json")
        params = link_params(mailoutbox[0])

        assert api_client.post(VERIFY_URL, params, format="json").status_code == 200
        assert User.objects.get(email="new@example.com").is_active
        assert api_client.post(VERIFY_URL, params, format="json").status_code == 400

    def test_verification_rejects_tampered_token(self, api_client, mailoutbox):
        api_client.post(REGISTER_URL, {"email": "new@example.com", "username": "newviewer", "password": PASSWORD}, format="json")
        params = {**link_params(mailoutbox[0]), "token": "abc-123"}

        assert api_client.post(VERIFY_URL, params, format="json").status_code == 400


@pytest.mark.django_db
class TestResendVerification:
    def test_new_link_activates_the_account(self, api_client, mailoutbox):
        api_client.post(REGISTER_URL, {"email": "new@example.com", "username": "newviewer", "password": PASSWORD}, format="json")

        response = api_client.post(RESEND_URL, {"email": "New@Example.com"}, format="json")

        assert response.status_code == 200
        assert len(mailoutbox) == 2
        assert mailoutbox[1].to == ["new@example.com"]
        assert api_client.post(VERIFY_URL, link_params(mailoutbox[1]), format="json").status_code == 200

    def test_confirmed_disabled_and_unknown_emails_get_same_answer_without_email(self, api_client, user, mailoutbox):
        User.objects.create_user(
            email="disabled@example.com", username="disabled", password=PASSWORD, email_verified_at=timezone.now(), is_active=False
        )
        emails = [user.email, "disabled@example.com", "nobody@example.com"]
        responses = [api_client.post(RESEND_URL, {"email": email}, format="json") for email in emails]

        assert [response.status_code for response in responses] == [200, 200, 200]
        assert len({response.json()["detail"] for response in responses}) == 1
        assert mailoutbox == []

    def test_rejects_invalid_email(self, api_client):
        assert api_client.post(RESEND_URL, {"email": "nope"}, format="json").status_code == 400

    def test_is_limited(self, api_client):
        statuses = [api_client.post(RESEND_URL, {"email": "nobody@example.com"}, format="json").status_code for _ in range(6)]

        assert statuses == [200] * 5 + [429]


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

        assert api_client.get(ACCOUNT_URL).json()["email"] == user.email

    @pytest.mark.parametrize("email, password", [("viewer@example.com", "wrong"), ("nobody@example.com", PASSWORD)])
    def test_wrong_credentials_give_one_generic_error(self, api_client, user, email, password):
        response = login(api_client, login=email, password=password)

        assert response.status_code == 401
        assert response.json()["code"] == "invalid_credentials"

    def test_unverified_user_is_told_to_confirm_email(self, api_client, user):
        User.objects.filter(pk=user.pk).update(email_verified_at=None, is_active=False)

        response = login(api_client)

        assert response.status_code == 403
        assert response.json()["code"] == "email_not_verified"

    def test_disabled_user_is_told_so(self, api_client, user):
        User.objects.filter(pk=user.pk).update(is_active=False)

        response = login(api_client)

        assert response.status_code == 403
        assert response.json()["code"] == "account_disabled"

    def test_disabled_user_cannot_reactivate_by_registering_again(self, api_client, user, mailoutbox):
        User.objects.filter(pk=user.pk).update(is_active=False)

        api_client.post(REGISTER_URL, {"email": user.email, "username": "again", "password": PASSWORD}, format="json")

        assert mailoutbox == []
        user.refresh_from_db()
        assert not user.is_active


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

    def test_refresh_ends_the_session_of_a_deleted_user(self, api_client, user):
        login(api_client)
        User.objects.filter(pk=user.pk).delete()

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
class TestAccount:
    def test_update_name(self, auth_client):
        response = auth_client.patch(ACCOUNT_URL, {"first_name": "Ada", "email": "hacker@example.com"}, format="json")

        assert response.status_code == 200
        assert response.json()["first_name"] == "Ada"
        assert response.json()["email"] == "viewer@example.com"  # read-only

    def test_password_change_requires_current_password(self, auth_client):
        response = auth_client.post(
            PASSWORD_CHANGE_URL, {"current_password": "wrong", "password": "N3w-Secret-Pass!"}, format="json"
        )
        assert response.status_code == 400

    def test_password_change_logs_out_other_sessions(self, api_client, user):
        other_device_refresh = login(api_client).cookies[COOKIE].value
        api_client.force_authenticate(user)

        response = api_client.post(
            PASSWORD_CHANGE_URL, {"current_password": PASSWORD, "password": "N3w-Secret-Pass!"}, format="json"
        )

        assert response.status_code == 200
        assert response.json()["access"]
        new_refresh = response.cookies[COOKIE].value
        api_client.cookies[COOKIE] = other_device_refresh
        assert api_client.post(REFRESH_URL).status_code == 401
        api_client.cookies[COOKIE] = new_refresh
        assert api_client.post(REFRESH_URL).status_code == 200

    def test_delete_account_requires_password(self, auth_client, user):
        assert auth_client.delete(ACCOUNT_URL, {"password": "wrong"}, format="json").status_code == 400
        assert auth_client.delete(ACCOUNT_URL, {"password": PASSWORD}, format="json").status_code == 204
        assert not User.objects.filter(pk=user.pk).exists()

    def test_password_guesses_are_limited_but_reading_the_account_is_not(self, auth_client):
        wrong = {"current_password": "wrong", "password": "N3w-Secret-Pass!"}
        guesses = [auth_client.post(PASSWORD_CHANGE_URL, wrong, format="json").status_code for _ in range(6)]
        guesses += [auth_client.delete(ACCOUNT_URL, {"password": "wrong"}, format="json").status_code for _ in range(5)]

        assert guesses == [400] * 10 + [429]
        assert all(auth_client.get(ACCOUNT_URL).status_code == 200 for _ in range(15))


@pytest.mark.django_db
class TestGeneralLimit:
    def test_anonymous_requests_are_limited_per_ip(self, api_client):
        statuses = [api_client.post(REFRESH_URL).status_code for _ in range(61)]

        assert statuses == [401] * 60 + [429]


@pytest.mark.django_db
class TestCleanup:
    def test_deletes_only_old_unverified_accounts(self, user):
        old = User.objects.create_user(email="old@example.com", password=PASSWORD, is_active=False)
        fresh = User.objects.create_user(email="fresh@example.com", password=PASSWORD, is_active=False)
        disabled = User.objects.create_user(
            email="disabled@example.com", password=PASSWORD, is_active=False, email_verified_at=timezone.now()
        )
        User.objects.filter(pk__in=[old.pk, disabled.pk, user.pk]).update(created_at=timezone.now() - timedelta(days=8))

        delete_unverified_accounts()

        assert set(User.objects.values_list("email", flat=True)) == {user.email, fresh.email, disabled.email}


@pytest.mark.django_db
class TestUsername:
    def test_login_with_username_or_email(self, api_client, user):
        assert login(api_client, login="viewer").status_code == 200
        assert login(api_client, login="VIEWER").status_code == 200
        assert login(api_client, login="VIEWER@Example.com").status_code == 200
        assert login(api_client, login="viewer", password="wrong").status_code == 401

    def test_register_requires_a_free_valid_username(self, api_client, user):
        def register(username, email="new@example.com"):
            data = {"email": email, "password": PASSWORD}
            if username is not None:
                data["username"] = username
            return api_client.post(REGISTER_URL, data, format="json")

        assert register(None).status_code == 400
        assert register("Viewer").json() == {"username": ["This username is already taken."]}
        assert "username" in register("no spaces!").json()
        assert "username" in register("ab").json()
        assert register("newviewer").status_code == 201
        assert get_user_model().objects.get(email="new@example.com").username == "newviewer"

    def test_taken_username_is_reported_even_for_a_registered_email(self, api_client, user):
        response = api_client.post(
            REGISTER_URL, {"email": user.email, "username": "viewer", "password": PASSWORD}, format="json"
        )

        assert response.status_code == 400

    def test_username_can_be_changed_but_must_stay_unique(self, auth_client, django_user_model):
        django_user_model.objects.create_user(email="other@example.com", username="taken", password=PASSWORD)

        assert auth_client.patch(ACCOUNT_URL, {"username": "TAKEN"}, format="json").status_code == 400
        assert auth_client.patch(ACCOUNT_URL, {"username": "ada.l"}, format="json").json()["username"] == "ada.l"
        assert auth_client.patch(ACCOUNT_URL, {"username": "ADA.L"}, format="json").status_code == 200

    def test_admin_login_accepts_username(self, client, django_user_model):
        django_user_model.objects.create_superuser(email="boss@example.com", username="boss", password=PASSWORD)

        response = client.post("/admin/login/", {"username": "boss", "password": PASSWORD, "next": "/admin/"})

        assert response.status_code == 302 and response.url == "/admin/"

    def test_username_is_generated_when_created_without_one(self, django_user_model):
        first = django_user_model.objects.create_user(email="sam+tag@example.com", password=PASSWORD)
        second = django_user_model.objects.create_user(email="sam+tag@other.com", password=PASSWORD)

        assert (first.username, second.username) == ("samtag", "samtag2")
