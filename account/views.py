import os
from datetime import timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.mail import send_mail
from django.utils import timezone
from dotenv import load_dotenv
from rest_framework import generics, status
from rest_framework.response import Response

from .models import EmailVerificationToken, PasswordResetToken
from .serializers import (
    EmailVerificationSerializer,
    PasswordResetConfirmSerializer,
    PasswordResetRequestSerializer,
    RegisterSerializer,
)

load_dotenv()  # take environment variables

User = get_user_model()

BACKEND_URL = os.environ.get("BACKEND_URL")


class RegisterView(generics.CreateAPIView):
    serializer_class = RegisterSerializer

    def perform_create(self, serializer):
        user = serializer.save()
        # create email verification token
        token = EmailVerificationToken.objects.create(user=user)
        verification_link = f"{BACKEND_URL}/api/verify-email/?token={token.token}"
        # send email
        send_mail(
            "Verify your email",
            f"Click the link to verify your email: {verification_link}",
            settings.DEFAULT_FROM_EMAIL,
            [user.email],
            fail_silently=False,
        )


class VerifyEmailView(generics.GenericAPIView):
    serializer_class = EmailVerificationSerializer

    def get(self, request):
        token_param = request.GET.get("token")
        try:
            token_obj = EmailVerificationToken.objects.get(token=token_param)
        except EmailVerificationToken.DoesNotExist:
            return Response(
                {"error": "Invalid token"}, status=status.HTTP_400_BAD_REQUEST
            )

        if token_obj.is_expired():
            return Response(
                {"error": "Token expired"}, status=status.HTTP_400_BAD_REQUEST
            )

        user = token_obj.user
        user.is_active = True
        user.save()
        token_obj.delete()
        return Response({"success": "Email verified"})


class PasswordResetRequestView(generics.GenericAPIView):
    serializer_class = PasswordResetRequestSerializer

    def post(self, request):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            user = User.objects.get(email=serializer.validated_data["email"])
        except User.DoesNotExist:
            return Response(
                {"success": "If email exists, reset link sent"}
            )  # prevent email enumeration

        token = PasswordResetToken.objects.create(user=user)
        reset_link = f"{BACKEND_URL}/api/password-reset-confirm/?token={token.token}"
        send_mail(
            "Reset your password",
            f"Click the link to reset your password: {reset_link}",
            settings.DEFAULT_FROM_EMAIL,
            [user.email],
            fail_silently=False,
        )
        return Response({"success": "If email exists, reset link sent"})


class PasswordResetConfirmView(generics.GenericAPIView):
    serializer_class = PasswordResetConfirmSerializer

    def post(self, request):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            token_obj = PasswordResetToken.objects.get(
                token=serializer.validated_data["token"]
            )
        except PasswordResetToken.DoesNotExist:
            return Response(
                {"error": "Invalid token"}, status=status.HTTP_400_BAD_REQUEST
            )

        if token_obj.is_expired():
            return Response(
                {"error": "Token expired"}, status=status.HTTP_400_BAD_REQUEST
            )

        user = token_obj.user
        user.set_password(serializer.validated_data["new_password"])
        user.save()
        token_obj.delete()
        return Response({"success": "Password reset successfully"})
