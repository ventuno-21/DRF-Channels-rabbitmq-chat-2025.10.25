from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from .models import User, Group, Membership, Message, Invitation


# Register a custom User admin
@admin.register(User)
class UserAdmin(BaseUserAdmin):
    # Use email field as the display and login field instead of username
    ordering = ("email",)
    list_display = ("email", "is_staff", "is_superuser", "is_discoverable")
    list_filter = ("is_staff", "is_superuser", "is_discoverable")
    search_fields = ("email", "first_name", "last_name")
    # specify fields for add/change pages
    fieldsets = (
        (None, {"fields": ("email", "password")}),
        ("Personal info", {"fields": ("first_name", "last_name")}),
        (
            "Permissions",
            {
                "fields": (
                    "is_active",
                    "is_staff",
                    "is_superuser",
                    "is_discoverable",
                    "groups",
                    "user_permissions",
                )
            },
        ),
    )
    add_fieldsets = (
        (
            None,
            {
                "classes": ("wide",),
                "fields": ("email", "password1", "password2"),
            },
        ),
    )


@admin.register(Group)
class GroupAdmin(admin.ModelAdmin):
    list_display = ("name", "allow_invites", "created_at")
    search_fields = ("name",)
    # show memberships inline in Group admin
    inlines = []


class MembershipInline(admin.TabularInline):
    # inline to show/edit memberships inside group or user pages
    model = Membership
    extra = 0
    readonly_fields = ("user", "role", "is_blocked")


# Attach inline to GroupAdmin and UserAdmin for easier management
GroupAdmin.inlines = [MembershipInline]

# For User admin, show memberships too
UserAdmin.inlines = [MembershipInline]


@admin.register(Membership)
class MembershipAdmin(admin.ModelAdmin):
    list_display = ("user", "group", "role", "is_blocked")
    list_filter = ("role", "is_blocked")


@admin.register(Message)
class MessageAdmin(admin.ModelAdmin):
    list_display = ("id", "sender", "group", "recipient", "message_type", "timestamp")
    list_filter = ("message_type", "timestamp")
    search_fields = ("content", "sender__email", "recipient__email", "group__name")


@admin.register(Invitation)
class InvitationAdmin(admin.ModelAdmin):
    list_display = ("group", "invited_user", "invited_by", "status", "created_at")
    list_filter = ("status",)
