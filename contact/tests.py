import pytest

CONTACT_URL = "/api/contact/"

MESSAGE = {
    "first_name": "Ada",
    "last_name": "Lovelace",
    "email": "ada@example.com",
    "message": "Hello!",
}


@pytest.mark.django_db
class TestContact:
    def test_sends_message_to_recipients(self, api_client, settings, mailoutbox):
        settings.CONTACT_RECIPIENTS = ["team@example.com"]

        response = api_client.post(CONTACT_URL, MESSAGE, format="json")

        assert response.status_code == 202
        assert mailoutbox[0].to == ["team@example.com"]
        assert mailoutbox[0].reply_to == ["ada@example.com"]
        assert "Ada Lovelace" in mailoutbox[0].subject

    def test_rejects_invalid_input(self, api_client, mailoutbox):
        response = api_client.post(CONTACT_URL, {**MESSAGE, "email": "not-an-email"}, format="json")

        assert response.status_code == 400
        assert mailoutbox == []

    def test_body_contains_all_details_and_names_are_single_line(self, api_client, settings, mailoutbox):
        settings.CONTACT_RECIPIENTS = ["team@example.com"]

        api_client.post(CONTACT_URL, {**MESSAGE, "last_name": "Love\nlace", "company": "ACME"}, format="json")

        mail = mailoutbox[0]
        assert mail.subject == "Videoflix contact request from Ada Love lace"
        assert "Company: ACME" in mail.body
        assert "Email: ada@example.com" in mail.body
        assert mail.body.endswith("Hello!")
