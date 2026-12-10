from django.contrib.auth.tokens import PasswordResetTokenGenerator, default_token_generator
from django.utils.encoding import force_bytes, force_str
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode

from user.models import User


class EmailVerificationTokenGenerator(PasswordResetTokenGenerator):
    key_salt = "user.tokens.EmailVerificationTokenGenerator"

    def _make_hash_value(self, user, timestamp):
        # Becomes invalid once the email is verified, so a link works only once.
        return f"{user.pk}{user.email_verified_at}{user.email}{timestamp}"


email_verification_token = EmailVerificationTokenGenerator()
password_reset_token = default_token_generator


def encode_uid(user):
    return urlsafe_base64_encode(force_bytes(user.pk))


def get_user_from_uid(uid):
    try:
        return User.objects.get(pk=force_str(urlsafe_base64_decode(uid)))
    except (TypeError, ValueError, OverflowError, User.DoesNotExist):
        return None
