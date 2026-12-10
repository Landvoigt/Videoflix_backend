from rest_framework import serializers

from user.models import User

from .fields import PasswordField, check_current_password, validate_new_password


class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ["id", "email", "first_name", "last_name", "created_at"]
        read_only_fields = ["id", "email", "created_at"]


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
