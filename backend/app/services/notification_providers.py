"""Outbound notification providers: Resend, webhook, and WhatsApp."""

from typing import Protocol

import httpx

from app.config import Settings
from app.models.user import User
from app.services.whatsapp_consent import whatsapp_opted_in


def message_with_link(message: str, link: str | None, settings: Settings) -> str:
    if not link:
        return message
    return f"{message}\n\n{settings.public_app_url.rstrip('/')}{link}"


class NotificationProvider(Protocol):
    name: str

    @property
    def enabled(self) -> bool: ...

    def can_send(self, user: User) -> bool: ...

    async def send(
        self, client: httpx.AsyncClient, user: User, message: str, link: str | None
    ) -> None: ...


class EmailProvider:
    name = "email"

    def __init__(self, settings: Settings):
        self.settings = settings

    @property
    def enabled(self) -> bool:
        return bool(self.settings.resend_api_key)

    def can_send(self, user: User) -> bool:
        return bool(user.email)

    async def send(
        self, client: httpx.AsyncClient, user: User, message: str, link: str | None
    ) -> None:
        response = await client.post(
            "https://api.resend.com/emails",
            headers={"Authorization": f"Bearer {self.settings.resend_api_key}"},
            json={
                "from": self.settings.notification_from_email,
                "to": [user.email],
                "subject": "Vouch notification",
                "text": message_with_link(message, link, self.settings),
            },
        )
        response.raise_for_status()


class WebhookProvider:
    name = "webhook"

    def __init__(self, settings: Settings):
        self.settings = settings

    @property
    def enabled(self) -> bool:
        return bool(self.settings.notification_webhook_url)

    def can_send(self, user: User) -> bool:
        return True

    async def send(
        self, client: httpx.AsyncClient, user: User, message: str, link: str | None
    ) -> None:
        response = await client.post(
            self.settings.notification_webhook_url,
            json={
                "to": user.email or user.phone_number or user.handle,
                "message": message,
                "link": link,
            },
        )
        response.raise_for_status()


class WhatsAppProvider:
    """Twilio or Meta Cloud API, selected by VOUCH_WHATSAPP_PROVIDER."""

    name = "whatsapp"

    def __init__(self, settings: Settings):
        self.settings = settings

    @property
    def enabled(self) -> bool:
        if self.settings.whatsapp_provider == "twilio":
            return bool(
                self.settings.twilio_account_sid
                and self.settings.twilio_auth_token
                and self.settings.twilio_whatsapp_from
            )
        if self.settings.whatsapp_provider == "meta":
            return bool(
                self.settings.whatsapp_access_token
                and self.settings.whatsapp_phone_number_id
            )
        return False

    def can_send(self, user: User) -> bool:
        return bool(user.phone_number) and whatsapp_opted_in(user)

    async def send(
        self, client: httpx.AsyncClient, user: User, message: str, link: str | None
    ) -> None:
        body = message_with_link(message, link, self.settings)
        if self.settings.whatsapp_provider == "twilio":
            await self._send_twilio(client, user.phone_number, body)
            return
        if self.settings.whatsapp_provider == "meta":
            await self._send_meta(client, user.phone_number, body)
            return
        raise RuntimeError("WhatsApp provider is not configured")

    async def _send_twilio(
        self, client: httpx.AsyncClient, phone: str, body: str
    ) -> None:
        sender = self.settings.twilio_whatsapp_from or ""
        if not sender.startswith("whatsapp:"):
            sender = f"whatsapp:{sender}"
        recipient = phone if phone.startswith("whatsapp:") else f"whatsapp:{phone}"
        response = await client.post(
            f"https://api.twilio.com/2010-04-01/Accounts/{self.settings.twilio_account_sid}/Messages.json",
            auth=(self.settings.twilio_account_sid or "", self.settings.twilio_auth_token or ""),
            data={"From": sender, "To": recipient, "Body": body},
        )
        response.raise_for_status()

    async def _send_meta(
        self, client: httpx.AsyncClient, phone: str, body: str
    ) -> None:
        response = await client.post(
            f"https://graph.facebook.com/{self.settings.whatsapp_api_version}/{self.settings.whatsapp_phone_number_id}/messages",
            headers={"Authorization": f"Bearer {self.settings.whatsapp_access_token}"},
            json={
                "messaging_product": "whatsapp",
                "to": phone,
                "type": "text",
                "text": {"body": body},
            },
        )
        response.raise_for_status()


def build_providers(settings: Settings) -> dict[str, NotificationProvider]:
    providers: list[NotificationProvider] = [
        EmailProvider(settings),
        WhatsAppProvider(settings),
        WebhookProvider(settings),
    ]
    return {p.name: p for p in providers}


def direct_channel_order(preferred_channel: str) -> list[str]:
    """Preferred direct channel first, then the other direct channel."""
    if preferred_channel == "whatsapp":
        return ["whatsapp", "email"]
    return ["email", "whatsapp"]
