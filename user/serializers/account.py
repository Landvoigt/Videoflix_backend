from rest_framework import serializers

from user.models import User

from .fields import PasswordField, UsernameField, check_current_password, check_username_free, validate_new_password


class UserSerializer(serializers.ModelSerializer):
    username = UsernameField(required=False)

    class Meta:
        model = User
        fields = ["id", "email", "username", "first_name", "last_name", "created_at"]
        read_only_fields = ["id", "email", "created_at"]

    def validate_username(self, value):
        return check_username_free(value, user=self.instance)


class PasswordChangeSerializer(serializers.Serializer):
    current_password = PasswordField()
    password = PasswordField()

    def validate_current_password(self, value):
        return check_current_password(self.context["request"].user, value)

    def validate(self, attrs):
        validate_new_password(attrs["password"], self.context["request"].user)
        return attrs


class UserAccountDeleteSerializer(serializers.Serializer):
    password = PasswordField()

    def validate_password(self, value):
        return check_current_password(self.context["request"].user, value)
