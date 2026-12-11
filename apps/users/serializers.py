import re
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from rest_framework import serializers
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer

User = get_user_model()
TELEGRAM_USERNAME_RE = re.compile(r"^[a-zA-Z0-9_]{5,32}$")


def normalize_telegram_username(value: str | None) -> str | None:
    """Strip leading @ and validate Telegram username format."""
    if value is None:
        return None
    cleaned = value.strip().lstrip("@")
    if not cleaned:
        return None
    if not TELEGRAM_USERNAME_RE.match(cleaned):
        raise serializers.ValidationError(
            "Telegram username 5-32 ta belgi (harf, raqam yoki _) dan iborat bo'lishi kerak."
        )
    return cleaned


class UserSerializer(serializers.ModelSerializer):
    """User representation serializer."""

    is_telegram_linked = serializers.BooleanField(read_only=True)

    class Meta:
        model = User
        fields = (
            "id",
            "email",
            "first_name",
            "last_name",
            "phone_number",
            "role",
            "is_staff",
            "telegram_username",
            "telegram_chat_id",
            "is_telegram_linked",
        )
        read_only_fields = (
            "id",
            "email",
            "role",
            "is_staff",
            "telegram_chat_id",
            "is_telegram_linked",
        )


class UserRegisterSerializer(serializers.ModelSerializer):
    """Serializer for user registration."""

    password = serializers.CharField(
        write_only=True,
        required=True,
        style={"input_type": "password"},
    )
    password_confirm = serializers.CharField(
        write_only=True,
        required=False,
        allow_null=True,
        style={"input_type": "password"},
    )

    class Meta:
        model = User
        fields = (
            "id",
            "email",
            "password",
            "password_confirm",
            "first_name",
            "last_name",
            "phone_number",
            "role",
        )
        read_only_fields = ("id", "role")

    def validate_email(self, value):
        if User.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError("Bu email manzili allaqachon ro'yxatdan o'tgan.")
        return value.lower()

    def validate_phone_number(self, value):
        if value:
            if not re.match(r"^\+998\d{9}$", value):
                raise serializers.ValidationError(
                    "Telefon raqami '+998XXXXXXXXX' formatida bo'lishi kerak."
                )
        return value

    def validate(self, attrs):
        password = attrs.get("password")
        password_confirm = attrs.get("password_confirm")

        if password_confirm is not None and password != password_confirm:
            raise serializers.ValidationError(
                {"password_confirm": "Parollar bir-biriga mos kelmadi."}
            )

        validate_password(password)
        return attrs

    def create(self, validated_data):
        validated_data.pop("password_confirm", None)
        # Ensure role cannot be set via registration endpoint
        validated_data["role"] = User.Role.USER
        return User.objects.create_user(**validated_data)


class UserProfileUpdateSerializer(serializers.ModelSerializer):
    """Serializer for updating user's profile."""

    is_telegram_linked = serializers.BooleanField(read_only=True)

    class Meta:
        model = User
        fields = (
            "id",
            "email",
            "first_name",
            "last_name",
            "phone_number",
            "role",
            "is_staff",
            "telegram_username",
            "telegram_chat_id",
            "is_telegram_linked",
        )
        read_only_fields = (
            "id",
            "email",
            "role",
            "is_staff",
            "telegram_chat_id",
            "is_telegram_linked",
        )

    def validate_phone_number(self, value):
        if value:
            if not re.match(r"^\+998\d{9}$", value):
                raise serializers.ValidationError(
                    "Telefon raqami '+998XXXXXXXXX' formatida bo'lishi kerak."
                )
        return value

    def validate_telegram_username(self, value):
        return normalize_telegram_username(value)


class CustomTokenObtainPairSerializer(TokenObtainPairSerializer):
    """Custom JWT login serializer with user info in login response."""

    username_field = "email"

    def validate(self, attrs):
        data = super().validate(attrs)
        data["user"] = UserSerializer(self.user).data
        return data
