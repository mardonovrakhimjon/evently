import secrets
from django.conf import settings
from django.contrib.auth import get_user_model
from drf_spectacular.utils import extend_schema, OpenApiResponse, inline_serializer
from rest_framework import permissions, serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.users.serializers import normalize_telegram_username

User = get_user_model()


class TelegramLinkView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    @extend_schema(
        tags=["Telegram"],
        summary="Botni bog'lash uchun havola olish",
        description="Foydalanuvchi uchun unikal token yaratadi va t.me bot havolasini qaytaradi. Ixtiyoriy ravishda telegram_username qabul qiladi.",
        request=inline_serializer(
            name="TelegramLinkRequest",
            fields={"telegram_username": serializers.CharField(required=False, allow_blank=True)},
        ),
        responses={
            200: inline_serializer(
                name="TelegramLinkResponse",
                fields={
                    "link": serializers.CharField(),
                    "bot_url": serializers.CharField(),
                    "link_token": serializers.CharField(),
                    "bot_username": serializers.CharField(),
                    "telegram_username": serializers.CharField(allow_null=True),
                },
            )
        },
    )
    def post(self, request):
        user = request.user
        update_fields = ["telegram_link_token"]

        if "telegram_username" in request.data:
            raw_username = request.data.get("telegram_username")
            try:
                normalized = normalize_telegram_username(raw_username)
            except serializers.ValidationError as exc:
                return Response(
                    {"telegram_username": exc.detail},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            if not normalized:
                return Response(
                    {"telegram_username": ["Telegram foydalanuvchi nomini kiriting (masalan, @username)."]},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            user.telegram_username = normalized
            update_fields.append("telegram_username")

        token = secrets.token_urlsafe(16)
        user.telegram_link_token = token
        user.save(update_fields=update_fields)

        bot_username = getattr(settings, "TELEGRAM_BOT_USERNAME", "EventlyBot")
        deep_link = f"https://t.me/{bot_username}?start={token}"
        return Response(
            {
                "link": deep_link,
                "bot_url": deep_link,
                "link_token": token,
                "bot_username": bot_username,
                "telegram_username": user.telegram_username,
            },
            status=status.HTTP_200_OK,
        )

    @extend_schema(
        tags=["Telegram"],
        summary="Telegram bog'lanishini uzish",
        description="Foydalanuvchining bog'langan Telegram chat ID sini tozalaydi.",
        responses={
            200: inline_serializer(
                name="TelegramUnlinkResponse",
                fields={"detail": serializers.CharField()},
            )
        },
    )
    def delete(self, request):
        user = request.user
        user.telegram_chat_id = None
        user.telegram_link_token = None
        user.save(update_fields=["telegram_chat_id", "telegram_link_token"])
        return Response(
            {"detail": "Telegram hisobi uzildi."},
            status=status.HTTP_200_OK,
        )


class TelegramConfirmView(APIView):
    permission_classes = [permissions.AllowAny]

    @extend_schema(
        tags=["Telegram"],
        summary="Telegram hisobini tasdiqlash va bog'lash (Faqat Bot uchun)",
        description="Bot ushbu endpointga X-Bot-Secret headeri bilan token, chat_id va username yuboradi.",
        request=inline_serializer(
            name="TelegramConfirmRequest",
            fields={
                "token": serializers.CharField(),
                "chat_id": serializers.IntegerField(),
                "username": serializers.CharField(required=False, allow_blank=True, allow_null=True),
            },
        ),
        responses={
            200: inline_serializer(
                name="TelegramConfirmResponse",
                fields={"detail": serializers.CharField()},
            ),
            400: OpenApiResponse(description="Token yaroqsiz, eskirgan yoki username mos kelmadi."),
            403: OpenApiResponse(description="Bot maxfiy kaliti noto'g'ri."),
        },
    )
    def post(self, request):
        bot_secret_header = request.headers.get("X-Bot-Secret")
        expected_secret = getattr(settings, "BOT_API_SECRET", "")

        if not expected_secret or bot_secret_header != expected_secret:
            return Response(
                {"detail": "Yaroqsiz bot maxfiy kaliti.", "code": "forbidden"},
                status=status.HTTP_403_FORBIDDEN,
            )

        token = request.data.get("token")
        chat_id = request.data.get("chat_id")
        raw_username = request.data.get("username")
        incoming_username = raw_username.strip().lstrip("@") if isinstance(raw_username, str) and raw_username.strip() else None

        if not token or not chat_id:
            return Response(
                {"detail": "token va chat_id maydonlari majburiy.", "code": "bad_request"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        user = User.objects.filter(telegram_link_token=token).first()
        if not user:
            return Response(
                {"detail": "Yaroqsiz yoki eskirgan token.", "code": "invalid_token"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if (
            user.telegram_username
            and incoming_username
            and user.telegram_username.lower() != incoming_username.lower()
        ):
            return Response(
                {
                    "detail": (
                        f"Ushbu havola @{user.telegram_username} Telegram foydalanuvchisi uchun yaratilgan. "
                        f"Siz @{incoming_username} hisobidan kirdingiz."
                    ),
                    "code": "username_mismatch",
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        # If another user had this chat_id, clear it
        User.objects.filter(telegram_chat_id=chat_id).exclude(id=user.id).update(
            telegram_chat_id=None
        )

        user.telegram_chat_id = chat_id
        user.telegram_link_token = None
        update_fields = ["telegram_chat_id", "telegram_link_token"]
        if incoming_username and not user.telegram_username:
            user.telegram_username = incoming_username
            update_fields.append("telegram_username")
        user.save(update_fields=update_fields)

        return Response(
            {"detail": "Hisobingiz muvaffaqiyatli bog'landi!"},
            status=status.HTTP_200_OK,
        )
