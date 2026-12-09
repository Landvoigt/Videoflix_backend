from urllib.parse import urlencode

from django.conf import settings

from videoflix.mail import queue_email

from .tokens import email_verification_token, encode_uid, password_reset_token


class AccountEmail:
    @staticmethod
    def frontend_link(path, user, token):
        query = urlencode({"uid": encode_uid(user), "token": token})
        return f"{settings.FRONTEND_URL}/{path}?{query}"

    @classmethod
    def send_verification(cls, user):
        link = cls.frontend_link("verify-email", user, email_verification_token.make_token(user))
        queue_email(
            subject="Confirm your Videoflix account",
            recipients=[user.email],
            text_body=(
                "Welcome to Videoflix!\n\n"
                f"Please confirm your email address by opening this link:\n{link}\n\n"
                "If you did not create an account, you can ignore this email."
            ),
            html_body=(
                "<p>Welcome to Videoflix!</p>"
                f'<p><a href="{link}">Confirm your email address</a></p>'
                "<p>If you did not create an account, you can ignore this email.</p>"
            ),
        )

    @classmethod
    def send_password_reset(cls, user):
        link = cls.frontend_link("reset-password", user, password_reset_token.make_token(user))
        queue_email(
            subject="Reset your Videoflix password",
            recipients=[user.email],
            text_body=(
                "You requested a new password for your Videoflix account.\n\n"
                f"Set a new password here:\n{link}\n\n"
                "If you did not request this, you can ignore this email."
            ),
            html_body=(
                "<p>You requested a new password for your Videoflix account.</p>"
                f'<p><a href="{link}">Set a new password</a></p>'
                "<p>If you did not request this, you can ignore this email.</p>"
            ),
        )
