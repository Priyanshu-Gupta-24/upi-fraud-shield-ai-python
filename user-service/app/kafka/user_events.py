import asyncio
import logging
from datetime import datetime

from app.core.config import settings
from app.kafka.producer import publish_event
from app.models.user import UpiVpa, User

logger = logging.getLogger(__name__)


_main_loop = None


def set_main_loop(loop):
    global _main_loop
    _main_loop = loop


def _run(coro):
    """Run coroutine from sync context safely."""
    try:
        if _main_loop and _main_loop.is_running():
            asyncio.run_coroutine_threadsafe(coro, _main_loop)
        else:
            asyncio.run(coro)
    except Exception as e:
        logger.error("Kafka publish error: %s", e)


async def _publish(event_type: str, payload: dict):
    user_id = payload.get("userId", "unknown")
    await publish_event(
        topic=settings.KAFKA_TOPIC_USER_EVENTS,
        key=str(user_id),
        event={"eventType": event_type, "timestamp": datetime.utcnow().isoformat(), **payload},
    )


def publish_user_registered(user: User):
    _run(_publish("USER_REGISTERED", {
        "userId": str(user.id),
        "username": user.username,
        "email": user.email,
        "phoneNumber": user.phone_number,
        "deviceId": user.device_id,
    }))


def publish_user_logged_in(user: User):
    _run(_publish("USER_LOGGED_IN", {
        "userId": str(user.id),
        "username": user.username,
        "deviceId": user.device_id,
    }))


def publish_user_updated(user: User):
    _run(_publish("USER_UPDATED", {
        "userId": str(user.id),
        "username": user.username,
        "email": user.email,
    }))


def publish_user_locked(user: User):
    _run(_publish("USER_LOCKED", {
        "userId": str(user.id),
        "username": user.username,
        "metadata": f'{{"lockedUntil":"{user.locked_until}"}}',
    }))


def publish_status_changed(user: User):
    _run(_publish("USER_STATUS_CHANGED", {
        "userId": str(user.id),
        "username": user.username,
        "metadata": f'{{"newStatus":"{user.status.value}"}}',
    }))


def publish_vpa_added(user: User, vpa: UpiVpa):
    _run(_publish("VPA_ADDED", {
        "userId": str(user.id),
        "username": user.username,
        "metadata": f'{{"vpa":"{vpa.vpa}"}}',
    }))


def publish_password_changed(user: User):
    _run(_publish("PASSWORD_CHANGED", {
        "userId": str(user.id),
        "username": user.username,
    }))
