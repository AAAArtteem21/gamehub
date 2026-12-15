import os
from django.core.asgi import get_asgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
django_asgi_app = get_asgi_application()

from channels.routing import ProtocolTypeRouter, URLRouter
from apps.users.channels_auth import TokenAuthMiddleware
from apps.lfg.routing import websocket_urlpatterns as lfg_websocket_urlpatterns
from apps.friends.routing import websocket_urlpatterns as friends_websocket_urlpatterns

application = ProtocolTypeRouter({
    "http": django_asgi_app,
    "websocket": TokenAuthMiddleware(
        URLRouter(lfg_websocket_urlpatterns + friends_websocket_urlpatterns)
    ),
})