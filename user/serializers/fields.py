from django.contrib.auth import password_validation
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from user.models import User


class EmailField(serializers.EmailField):
    def to_internal_value(self, data):
        return User.objects.normalize_email(super().to_internal_value(data))


class PasswordField(serializers.CharField):
    def __init__(self, **kwargs):
        kwargs.setdefault("write_only", True)
        kwargs.setdefault("trim_whitespace", False)
        kwargs.setdefault("style", {"input_type": "password"})
        super().__init__(**kwargs)


def validate_new_password(password, user):
    try:
        password_validation.validate_password(password, user=user)
    except DjangoValidationError as error:
        raise serializers.ValidationError({"password": list(error.messages)})


def check_current_password(user, password):
    if not user.check_password(password):
        raise serializers.ValidationError("The password is wrong.")
    return password
