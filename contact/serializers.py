from rest_framework import serializers

from .contact_request import ContactRequest


class ContactSerializer(serializers.Serializer):
    first_name = serializers.CharField(max_length=60)
    last_name = serializers.CharField(max_length=60)
    company = serializers.CharField(max_length=100, required=False, allow_blank=True, default="")
    email = serializers.EmailField()
    message = serializers.CharField(max_length=3000)

    def create(self, validated_data):
        contact_request = ContactRequest(**validated_data)
        contact_request.send()
        return contact_request
