from django.contrib.auth import password_validation
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from user.models import User
from user.validators import validate_username


class EmailField(serializers.EmailField):
    def to_internal_value(self, data):
        return User.objects.normalize_email(super().to_internal_value(data))


class UsernameField(serializers.CharField):
    def __init__(self, **kwargs):
        kwargs.setdefault("max_length", 30)
        kwargs.setdefault("validators", [validate_username])
        super().__init__(**kwargs)


def check_username_free(username, user=None):
    if User.objects.username_is_taken(username, exclude=user):
        raise serializers.ValidationError("This username is already taken.")
    return username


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
