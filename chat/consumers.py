import json

from asgiref.sync import sync_to_async
from channels.generic.websocket import AsyncWebsocketConsumer
from django.conf import settings
from django.contrib.auth import get_user_model
from django.utils import timezone
from jwt import decode as jwt_decode
from rest_framework_simplejwt.exceptions import InvalidToken, TokenError
from rest_framework_simplejwt.tokens import UntypedToken

from .models import Group, Membership, Message

User = get_user_model()


class ChatConsumer(AsyncWebsocketConsumer):
    async def connect(self):
        """
        Called when websocket is connecting.
        We determine whether this is a group chat or private chat based on the room_name.
        Validate membership/permissions, then accept and add to group.
        """
        self.token = self.scope["query_string"].decode().split("token=")
        if len(self.token) != 2:
            await self.close()
            return

        access_token = self.token[1]

        try:
            # decode the token (verify signature, expiration, etc.)
            validated_token = UntypedToken(access_token)
            payload = jwt_decode(
                access_token, settings.SECRET_KEY, algorithms=["HS256"]
            )
            user_id = payload.get("user_id")
            self.user = await sync_to_async(User.objects.get)(id=user_id)
            if not self.user.is_active:
                await self.close()
                return
        except (InvalidToken, TokenError, User.DoesNotExist, Exception):
            await self.close()
            return
        #  get the room name from URL kwargs
        self.room_name = self.scope["url_route"]["kwargs"]["room_name"]
        # Decide if this is a private chat or group based on naming convention.
        # We'll use 'group_<id>' for group rooms and 'private_<user1>_<user2>' for private chats.
        self.user = self.scope.get("user")
        if not self.user or not self.user.is_authenticated:
            # Reject connection if not authenticated
            await self.close()
            return

        # Determine room type
        if self.room_name.startswith("group_"):
            # Group chat: format group_<group_id>
            try:
                group_id = int(self.room_name.split("_", 1)[1])
            except Exception:
                await self.close()
                return

            try:
                self.group = await self._get_group(group_id)
            except Group.DoesNotExist:
                await self.close()
                return

            # permission: user must be a member and not blocked
            is_member = await self._is_member(self.user.id, self.group.id)
            if not is_member:
                # Not a member -> close
                await self.close()
                return

            blocked = await self._is_blocked(self.user.id, self.group.id)
            if blocked:
                # Blocked users cannot connect to the group
                await self.close()
                return

            self.group_name = f"group_{self.group.id}"
            # add to channel layer group
            await self.channel_layer.group_add(self.group_name, self.channel_name)
            await self.accept()
        elif self.room_name.startswith("private_"):
            # Private chat: format private_<email1>_<email2> or private_<id1>_<id2>
            # For determinism, frontend should request consistent room name (e.g., sorted user ids)
            self.group_name = self.room_name  # treat private chat as its own group name
            # We also check that the connecting user is one of the participants
            parts = self.room_name.split("_", 2)
            # expect: ["private", "<id1>", "<id2>"] or three(3) parts
            if len(parts) != 3:
                await self.close()
                return
            try:
                id1 = int(parts[1])
                id2 = int(parts[2])
            except ValueError:
                await self.close()
                return
            if self.user.id not in (id1, id2):
                await self.close()
                return

            # check blocking: if either user blocked the other, close
            other_id = id2 if self.user.id == id1 else id1
            blocked = await self._is_user_blocked(self.user.id, other_id)
            if blocked:
                await self.close()
                return

            await self.channel_layer.group_add(self.group_name, self.channel_name)
            await self.accept()
        else:
            # unknown room type
            await self.close()
            return

    async def disconnect(self, close_code):
        """
        Called when websocket disconnects. Remove from any joined group.
        """
        # leave the group to stop receiving messages
        if hasattr(self, "group_name"):
            await self.channel_layer.group_discard(self.group_name, self.channel_name)

    async def receive(self, text_data=None, bytes_data=None):
        """
        Called when a message is received from the websocket client.
        Expected JSON payload:
        {
            "message": "text or file url",
            "message_type": "text" | "file" | "emoji",
            # for private chats, recipient id could be included; for groups, group id not required
            "recipient_id": optional int,
            "timestamp": optional client timestamp
        }
        """
        try:
            data = json.loads(text_data)
        except Exception:
            return

        message_text = data.get("message", "")
        message_type = data.get("message_type", "text")
        timestamp = timezone.now()

        # Save message to database and broadcast
        if self.room_name.startswith("group_"):
            # group message
            msg = await self._save_group_message(
                self.user, self.group, message_text, message_type, timestamp
            )
            payload = {
                "id": msg.id,
                "sender_id": self.user.id,
                "sender_email": self.user.email,
                "group_id": self.group.id,
                "message": (
                    msg.content
                    if msg.message_type != "file"
                    else (msg.file.name if msg.file else "")
                ),
                "message_type": msg.message_type,
                "timestamp": msg.timestamp.isoformat(),
            }
            await self.channel_layer.group_send(
                # chat_message will be recall because we use chat.message as a type
                self.group_name,
                {"type": "chat.message", "payload": payload},
            )
        else:
            # private message
            parts = self.room_name.split("_", 2)
            id1 = int(parts[1])
            id2 = int(parts[2])
            other_id = id2 if self.user.id == id1 else id1
            try:
                recipient = await self._get_user(other_id)
            except User.DoesNotExist:
                return

            # Save private message
            msg = await self._save_private_message(
                self.user, recipient, message_text, message_type, timestamp
            )
            payload = {
                "id": msg.id,
                "sender_id": self.user.id,
                "sender_email": self.user.email,
                "recipient_id": recipient.id,
                "message": (
                    msg.content
                    if msg.message_type != "file"
                    else (msg.file.name if msg.file else "")
                ),
                "message_type": msg.message_type,
                "timestamp": msg.timestamp.isoformat(),
            }
            await self.channel_layer.group_send(
                # chat_message will be recall because we use chat.message as a type
                self.group_name,
                {"type": "chat.message", "payload": payload},
            )

    async def chat_message(self, event):
        """
        Handler for events sent to the group.
        Simply forward the payload as JSON to the WebSocket.
        you can get payload through "event"
        """
        payload = event.get("payload", {})
        await self.send(text_data=json.dumps(payload))

    # <><><><><><><><><><><><>
    # Helper async DB methods
    # <><><><><><><><><><><><>
    async def _get_group(self, group_id):
        # English: fetch group from DB asynchronously
        return await sync_to_async(Group.objects.get)(id=group_id)

    async def _get_user(self, user_id):
        return await sync_to_async(User.objects.get)(id=user_id)

    async def _is_member(self, user_id, group_id):
        #  check membership exists
        return await sync_to_async(
            Membership.objects.filter(user_id=user_id, group_id=group_id).exists
        )()

    async def _is_blocked(self, user_id, group_id):

        qs = Membership.objects.filter(
            user_id=user_id, group_id=group_id, is_blocked=True
        )
        return await sync_to_async(qs.exists)()

    async def _is_user_blocked(self, user_a_id, user_b_id):
        """
        Check if either user has blocked the other globally.
        For now, we check Membership.is_blocked across shared groups or global block logic.
        (In this simplified implementation, we just return False.)
        """
        # Simplest implementation: no global block table, return False
        return False

    async def _save_group_message(
        self, sender, group, content, message_type, timestamp
    ):
        """
        Save a message for a group.
        Note: For file messages, content may contain the file path relative to MEDIA_ROOT.
        """
        from asgiref.sync import sync_to_async

        def _create():
            msg = Message.objects.create(
                sender=sender,
                group=group,
                content=content if message_type != "file" else "",
                message_type=message_type,
                timestamp=timestamp,
            )
            # If file type and content contains file path, assign to FileField name
            if message_type == "file" and content:
                # content expected to be the relative file path under MEDIA_ROOT
                msg.file.name = content  # store path (e.g., "chat_files/xyz.png")
                msg.save()
            return msg

        return await sync_to_async(_create)()

    async def _save_private_message(
        self, sender, recipient, content, message_type, timestamp
    ):
        from asgiref.sync import sync_to_async

        def _create():
            msg = Message.objects.create(
                sender=sender,
                recipient=recipient,
                content=content if message_type != "file" else "",
                message_type=message_type,
                timestamp=timestamp,
            )
            if message_type == "file" and content:
                msg.file.name = content
                msg.save()
            return msg

        return await sync_to_async(_create)()
