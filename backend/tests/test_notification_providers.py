"""Unit tests for notification provider selection and payloads."""

import json

import httpx
import pytest

from app.config import Settings
from app.models.user import User
from app.services.notification_providers import (
    WhatsAppProvider,
    build_providers,
    direct_channel_order,
)


def _user(phone="+919876543210", email="user@example.com"):
    return User(handle="juror", email=email, phone_number=phone)


def _settings(**overrides):
    values = {
        "public_app_url": "https://vouch.example",
        "resend_api_key": None,
        "notification_webhook_url": None,
        "whatsapp_provider": "disabled",
        "twilio_account_sid": None,
        "twilio_auth_token": None,
        "twilio_whatsapp_from": None,
        "whatsapp_access_token": None,
        "whatsapp_phone_number_id": None,
    }
    values.update(overrides)
    return Settings(**values)


def test_whatsapp_is_off_by_default():
    providers = build_providers(_settings())
    assert providers["whatsapp"].enabled is False
    assert direct_channel_order("email") == ["email", "whatsapp"]
    assert direct_channel_order("whatsapp") == ["whatsapp", "email"]


@pytest.mark.asyncio
async def test_twilio_whatsapp_payload():
    settings = _settings(
        whatsapp_provider="twilio",
        twilio_account_sid="AC123",
        twilio_auth_token="token",
        twilio_whatsapp_from="+14155238886",
    )
    provider = WhatsAppProvider(settings)
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["body"] = request.content.decode()
        return httpx.Response(200, json={"sid": "SM123"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        await provider.send(client, _user(), "Your jury invite is ready", "/commitment/abc")

    assert "AC123/Messages.json" in captured["url"]
    assert "whatsapp%3A%2B919876543210" in captured["body"]
    assert "Your+jury+invite+is+ready" in captured["body"]
    assert "https%3A%2F%2Fvouch.example%2Fcommitment%2Fabc" in captured["body"]


@pytest.mark.asyncio
async def test_meta_whatsapp_payload():
    settings = _settings(
        whatsapp_provider="meta",
        whatsapp_access_token="meta-token",
        whatsapp_phone_number_id="123456",
    )
    provider = WhatsAppProvider(settings)
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["json"] = json.loads(request.content)
        return httpx.Response(200, json={"messages": [{"id": "wamid.1"}]})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        await provider.send(client, _user(), "Your jury invite is ready", "/commitment/abc")

    assert captured["url"].endswith("/v20.0/123456/messages")
    assert captured["json"]["to"] == "+919876543210"
    assert captured["json"]["text"]["body"].endswith("https://vouch.example/commitment/abc")
