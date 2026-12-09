"""WhatsApp consent, masking, and provider-gating tests."""

from datetime import datetime, timedelta
import uuid

import pytest

from app.config import Settings
from app.models.user import User
from app.routers.users import (
    WhatsAppOptInRequest,
    whatsapp_opt_in,
    whatsapp_opt_out,
)
from app.schemas import UserPublic
from app.services.notification_providers import WhatsAppProvider
from app.services.whatsapp_consent import mask_phone, whatsapp_opted_in


class FakeDB:
    async def commit(self):
        return None

    async def refresh(self, _obj):
        return None


def _settings():
    return Settings(
        whatsapp_provider="twilio",
        twilio_account_sid="AC123",
        twilio_auth_token="token",
        twilio_whatsapp_from="+14155238886",
    )


def _user(**overrides):
    values = {
        "id": uuid.uuid4(),
        "handle": "consenting",
        "email": "consent@example.com",
        "phone_number": "+919876543210",
        "created_at": datetime.utcnow(),
        "reputation_score": 0,
        "current_streak": 0,
        "longest_streak": 0,
        "preferred_channel": "email",
        "locale": "en",
    }
    values.update(overrides)
    return User(**values)


def test_mask_phone_keeps_prefix_and_last_two_digits():
    assert mask_phone("+919876543210") == "+91********10"
    assert mask_phone(None) is None


def test_public_user_never_serializes_the_raw_phone():
    now = datetime.utcnow()
    user = _user(whatsapp_opt_in_at=now)
    payload = UserPublic.model_validate(user).model_dump()
    assert "phone_number" not in payload
    assert payload["phone_number_masked"] == "+91********10"
    assert payload["whatsapp_opted_in"] is True


@pytest.mark.asyncio
async def test_opt_in_records_timestamp_and_opt_out_withdraws_consent():
    user = _user()
    await whatsapp_opt_in(
        WhatsAppOptInRequest(phone_number="+919876543210"),
        db=FakeDB(),
        current_user=user,
    )
    assert user.whatsapp_opt_in_at is not None
    assert whatsapp_opted_in(user) is True

    await whatsapp_opt_out(db=FakeDB(), current_user=user)
    assert user.whatsapp_opt_out_at is not None
    assert whatsapp_opted_in(user) is False


def test_whatsapp_provider_requires_recorded_opt_in():
    provider = WhatsAppProvider(_settings())
    user = _user()
    assert provider.can_send(user) is False

    user.whatsapp_opt_in_at = datetime.utcnow()
    assert provider.can_send(user) is True

    user.whatsapp_opt_out_at = user.whatsapp_opt_in_at + timedelta(minutes=1)
    assert provider.can_send(user) is False
