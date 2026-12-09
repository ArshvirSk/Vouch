"""Deliver pending notifications through optional external channels.

Nothing is sent unless Resend, WhatsApp, or a webhook is configured, so local
tests and deployments without credentials keep working. Delivery is off the
request path: the scheduler (or POST /admin/run-jobs) drains the outbox.

The user's preferred direct channel is tried first, then the other direct
channel, then the webhook integration sink. A successful delivery records the
channel and clears the error; a failed run increments the retry count.
"""

import logging
from datetime import datetime, timezone

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.models.notification import Notification
from app.models.user import User
from app.services.notification_providers import build_providers, direct_channel_order
from app.services.whatsapp_consent import mask_phone_in_text

logger = logging.getLogger(__name__)


async def deliver_pending_notifications(db: AsyncSession, limit: int = 50) -> dict:
    settings = get_settings()
    providers = build_providers(settings)
    if not any(p.enabled for p in providers.values()):
        return {"configured": False, "delivered": 0, "failed": 0}

    query = (
        select(Notification, User)
        .join(User, User.id == Notification.user_id)
        .where(Notification.delivered_at.is_(None))
        .order_by(Notification.created_at.asc())
        .limit(limit)
    )
    result = await db.execute(query)
    rows = result.all()
    delivered = 0
    failed = 0

    async with httpx.AsyncClient(timeout=10) as client:
        for notification, user in rows:
            notification.delivery_attempts = (notification.delivery_attempts or 0) + 1
            errors: list[str] = []
            sent_channels: list[str] = []
            direct_attempted = False

            for channel in direct_channel_order(user.preferred_channel):
                provider = providers.get(channel)
                if provider is None or not provider.enabled or not provider.can_send(user):
                    continue
                direct_attempted = True
                try:
                    await provider.send(client, user, notification.message, notification.link)
                    sent_channels.append(channel)
                    break
                except Exception as exc:  # noqa: BLE001 - try the next channel
                    errors.append(f"{channel}: {exc}")

            webhook = providers["webhook"]
            if webhook.enabled:
                try:
                    await webhook.send(client, user, notification.message, notification.link)
                    sent_channels.append("webhook")
                except Exception as exc:  # noqa: BLE001 - keep the outbox moving
                    errors.append(f"webhook: {exc}")

            if not direct_attempted and not webhook.enabled:
                errors.append("no delivery channel: add an email, phone number, or webhook")

            if sent_channels:
                notification.delivered_at = datetime.now(timezone.utc).replace(tzinfo=None)
                notification.delivery_channel = ",".join(sent_channels)[:100]
                notification.delivery_error = None
                delivered += 1
            else:
                safe_error = mask_phone_in_text("; ".join(errors), user.phone_number)
                notification.delivery_error = (safe_error or "delivery failed")[:500]
                failed += 1
                logger.warning(
                    "Notification %s delivery failed: %s",
                    notification.id,
                    notification.delivery_error,
                )

    await db.commit()
    return {"configured": True, "delivered": delivered, "failed": failed}
