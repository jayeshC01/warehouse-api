from rest_framework import serializers

from warehouse.security.password_encoder import MAX_LENGTH


class LoginRequest(serializers.Serializer):
    username = serializers.CharField(max_length=150)
    password = serializers.CharField(
        max_length=MAX_LENGTH, trim_whitespace=False,
        error_messages={"max_length": f"Must be at most {MAX_LENGTH} characters long."},
    )
