from rest_framework import serializers

from user.models import User
from user.services.tokens import email_verification_token, get_user_from_uid, password_reset_token

from .account import UserSerializer
from .fields import EmailField, PasswordField, UsernameField, check_username_free, validate_new_password


class UserRegisterSerializer(serializers.Serializer):
    email = EmailField()
    username = UsernameField()
    password = PasswordField()

    def validate_username(self, value):
        return check_username_free(value)

    def validate(self, attrs):
        validate_new_password(attrs["password"], User(email=attrs["email"], username=attrs["username"]))
        return attrs


class SessionLoginSerializer(serializers.Serializer):
    login = serializers.CharField()
    password = PasswordField()


class PasswordResetSerializer(serializers.Serializer):
    email = EmailField()


class UidTokenSerializer(serializers.Serializer):
    token_generator = None

    uid = serializers.CharField()
    token = serializers.CharField()

    def validate(self, attrs):
        user = get_user_from_uid(attrs["uid"])
        if user is None or not self.token_generator.check_token(user, attrs["token"]):
            raise serializers.ValidationError("This link is invalid or has expired.")
        attrs["user"] = user
        return attrs


class EmailVerifySerializer(UidTokenSerializer):
    token_generator = email_verification_token


class EmailVerifyResendSerializer(serializers.Serializer):
    email = EmailField()


class PasswordResetConfirmSerializer(UidTokenSerializer):
    token_generator = password_reset_token

    password = PasswordField()

    def validate(self, attrs):
        attrs = super().validate(attrs)
        validate_new_password(attrs["password"], attrs["user"])
        return attrs


class AccessTokenSerializer(serializers.Serializer):
    access = serializers.CharField()


class SessionSerializer(AccessTokenSerializer):
    user = UserSerializer()
