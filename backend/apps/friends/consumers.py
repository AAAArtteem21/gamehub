import json
from channels.generic.websocket import AsyncWebsocketConsumer
from channels.db import database_sync_to_async
from django.contrib.auth.models import AnonymousUser


class PresenceConsumer(AsyncWebsocketConsumer):
    GROUP_NAME = "presence_global"

    async def connect(self):
        user = self.scope["user"]
        if isinstance(user, AnonymousUser) or not user.is_authenticated:
            await self.close()
            return

        await self.channel_layer.group_add(self.GROUP_NAME, self.channel_name)
        await self.accept()

        await self.send_initial_presence(user)

    async def disconnect(self, close_code):
        if hasattr(self, "channel_name"):
            await self.channel_layer.group_discard(self.GROUP_NAME, self.channel_name)

    async def receive(self, text_data):
        try:
            data = json.loads(text_data)
        except json.JSONDecodeError:
            return

        msg_type = data.get("type")
        if msg_type == "ping":
            await self.send(text_data=json.dumps({"type": "pong"}))
        elif msg_type == "update":
            await self.broadcast_presence_update(data)

    async def send_initial_presence(self, user):
        online_users = await self.get_online_users(user)
        await self.send(text_data=json.dumps({
            "type": "initial",
            "users": online_users,
        }))

    async def broadcast_presence_update(self, data):
        await self.channel_layer.group_send(
            self.GROUP_NAME,
            {
                "type": "presence_update",
                "user_id": data.get("user_id"),
                "status": data.get("status"),
                "note": data.get("note", ""),
                "game": data.get("game", ""),
                "updated_at": data.get("updated_at"),
            }
        )

    async def presence_update(self, event):
        await self.send(text_data=json.dumps({
            "type": "update",
            "user_id": event["user_id"],
            "status": event["status"],
            "note": event.get("note", ""),
            "game": event.get("game", ""),
            "updated_at": event["updated_at"],
        }))

    @database_sync_to_async
    def get_online_users(self, current_user):
        from django.contrib.auth import get_user_model
        from .models import PlayStatus
        from .serializers import user_card

        User = get_user_model()
        qs = (
            User.objects.exclude(id=current_user.id)
            .filter(presence__status__in=[PlayStatus.FREE, PlayStatus.LFG, PlayStatus.RANKED])
            .select_related("profile", "presence")
            .order_by("-presence__updated_at")[:50]
        )
        return [user_card(u) for u in qs]