from app.core.config import settings
from slowapi import Limiter
from slowapi.util import get_remote_address


def ip_del_cliente(request) -> str:
    """La IP de quien hace el pedido. En Railway la conexión llega desde su proxy, que informa
    la original en X-Real-IP: sin esto, todos los usuarios comparten un mismo cupo."""
    return request.headers.get("x-real-ip") or get_remote_address(request)


limiter = Limiter(
    key_func=ip_del_cliente,
    storage_uri=settings.REDIS_URL if settings.REDIS_URL else "memory://",
    swallow_errors=True,
    storage_options={
        "socket_connect_timeout": 2,
        "socket_timeout": 2,
        "retry_on_timeout": True,
    },
)