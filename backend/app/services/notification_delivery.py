"""Deliver pending notifications through optional external channels.

Nothing is sent unless Resend or a webhook is configured, so local tests and
deployments without credentials keep working. Delivery is off the request
path: the scheduler (or POST /admin/run-jobs) drains the outbox.
"""

import logging
from datetime import datetime, timezone

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.models.notification import Notification
from app.models.user import User

logger = logging.getLogger(__name__)


async def _send_email(client: httpx.AsyncClient, to: str, message: str) -> None:
    settings = get_settings()
    response = await client.post(
        "https://api.resend.com/emails",
        headers={"Authorization": f"Bearer {settings.resend_api_key}"},
        json={
            "from": settings.notification_from_email,
            "to": [to],
            "subject": "Vouch notification",
            "text": message,
        },
    )
    response.raise_for_status()


async def _send_webhook(client: httpx.AsyncClient, to: str, message: str) -> None:
    settings = get_settings()
    response = await client.post(
        settings.notification_webhook_url,
        json={"to": to, "message": message},
    )
    response.raise_for_status()


async def deliver_pending_notifications(db: AsyncSession, limit: int = 50) -> dict:
    settings = get_settings()
    if not settings.resend_api_key and not settings.notification_webhook_url:
        return {"configured": False, "delivered": 0, "failed": 0}

    query = (
        select(Notification, User)
        .join(User, User.id == Notification.user_id)
        .where(Notification.delivered_at.is_(None))
        .order_by(Notification.created_at.asc())
        .limit(limit)
    )
    if not settings.notification_webhook_url:
        # With email-only delivery, a user without a usable address has no
        # channel. Treat blank addresses as missing, not deliverable.
        query = query.where(User.email.is_not(None), User.email != "")
    result = await db.execute(query)
    rows = result.all()
    delivered = 0
    failed = 0

    async with httpx.AsyncClient(timeout=10) as client:
        for notification, user in rows:
            errors: list[str] = []
            sent = False

            if settings.resend_api_key and user.email:
                try:
                    await _send_email(client, user.email, notification.message)
                    sent = True
                except Exception as exc:  # noqa: BLE001 - try the next channel
                    errors.append(f"email: {exc}")

            if settings.notification_webhook_url:
                try:
                    await _send_webhook(
                        client, user.email or user.handle, notification.message
                    )
                    sent = True
                except Exception as exc:  # noqa: BLE001 - keep the outbox moving
                    errors.append(f"webhook: {exc}")

            if errors:
                notification.delivery_error = "; ".join(errors)[:500]
                failed += 1
                logger.warning(
                    "Notification %s delivery failed: %s",
                    notification.id,
                    notification.delivery_error,
                )
            if sent:
                notification.delivered_at = datetime.now(timezone.utc).replace(
                    tzinfo=None
                )
                notification.delivery_error = None
                delivered += 1

    await db.commit()
    return {"configured": True, "delivered": delivered, "failed": failed}
