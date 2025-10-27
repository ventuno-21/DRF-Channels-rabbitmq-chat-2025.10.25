from django.db import models
from django.contrib.auth import get_user_model


User = get_user_model()


class Group(models.Model):
    name = models.CharField(max_length=100)
    description = models.TextField(blank=True)
    allow_invites = models.BooleanField(default=True)  # if main admin allows invites
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name


class Membership(models.Model):
    MEMBER = "member"
    ADMIN = "admin"
    ROLE_CHOICES = [
        (MEMBER, "Member"),
        (ADMIN, "Admin"),
    ]

    user = models.ForeignKey(User, on_delete=models.CASCADE)
    group = models.ForeignKey(Group, on_delete=models.CASCADE)
    role = models.CharField(max_length=10, choices=ROLE_CHOICES, default=MEMBER)
    is_blocked = models.BooleanField(default=False)  # block user from group

    class Meta:
        unique_together = (
            "user",
            "group",
        )  # user can only have one membership per group

    def __str__(self):
        return f"{self.user.email} in {self.group.name} ({self.role})"


class Message(models.Model):
    TEXT = "text"
    FILE = "file"
    EMOJI = "emoji"
    TYPE_CHOICES = [
        (TEXT, "Text"),
        (FILE, "File"),
        (EMOJI, "Emoji"),
    ]

    sender = models.ForeignKey(User, on_delete=models.CASCADE)
    group = models.ForeignKey(Group, on_delete=models.CASCADE, null=True, blank=True)
    recipient = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="private_messages",
    )
    content = models.TextField(blank=True, null=True)
    message_type = models.CharField(max_length=10, choices=TYPE_CHOICES, default=TEXT)
    file = models.FileField(upload_to="chat_files/", blank=True, null=True)
    timestamp = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        if self.group:
            return f"Group:{self.group.name} - {self.sender.email}: {self.content}"
        else:
            return (
                f"Private:{self.sender.email} -> {self.recipient.email}: {self.content}"
            )


class Invitation(models.Model):
    PENDING = "pending"
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    STATUS_CHOICES = [
        (PENDING, "Pending"),
        (ACCEPTED, "Accepted"),
        (REJECTED, "Rejected"),
    ]

    group = models.ForeignKey(Group, on_delete=models.CASCADE)
    invited_user = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name="invitations"
    )
    invited_by = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name="sent_invitations"
    )
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default=PENDING)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Invite {self.invited_user.email} to {self.group.name} by {self.invited_by.email} [{self.status}]"
