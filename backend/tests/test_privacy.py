"""Account deletion, data export, phone encryption and proxy-aware limits."""

import os
import sys
import uuid
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
import pytest_asyncio
from sqlalchemy import JSON, DefaultClause, select, text as sa_text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.database import Base
from app.middleware.rate_limit import client_ip
from app.models.commitment import Commitment, CommitmentJuror, CommitmentStatus
from app.models.notification import Notification, NotificationType
from app.models.saved import SavedCommitment
from app.models.user import User
from app.models.vote import Vote, VoteChoice
from app.routers.users import delete_me, export_me
from app.services.field_crypto import (
    PREFIX,
    decrypt_phone,
    encrypt_phone,
    is_encrypted,
)


@pytest.fixture(scope="session", autouse=True)
def _sqlite_compat():
    JSONB.cache_ok = True
    for table in Base.metadata.tables.values():
        for col in table.columns:
            if isinstance(col.type, JSONB):
                col.type = JSON()
            if col.server_default is not None:
                default_sql = str(col.server_default.arg)
                if "gen_random_uuid" in default_sql:
                    col.server_default = None
                elif default_sql == "now()":
                    col.server_default = DefaultClause(sa_text("CURRENT_TIMESTAMP"))
    yield


@pytest_asyncio.fixture
async def db():
    engine = create_async_engine("sqlite+aiosqlite://")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    maker = async_sessionmaker(engine, expire_on_commit=False)
    async with maker() as session:
        yield session
    await engine.dispose()


def test_phone_encryption_roundtrip_and_legacy_passthrough():
    number = "+919876543210"
    token = encrypt_phone(number)
    assert token is not None and token.startswith(PREFIX)
    assert number not in token
    assert decrypt_phone(token) == number
    # A value written before the change stays readable.
    assert decrypt_phone(number) == number
    assert not is_encrypted(number)


@pytest.mark.asyncio
async def test_orm_stores_ciphertext_and_reads_plaintext(db):
    user = User(handle="phone_user", email="phone@t.dev", phone_number="+919876543210")
    db.add(user)
    await db.commit()

    raw = (await db.execute(
        sa_text("SELECT phone_number FROM users WHERE handle = 'phone_user'")
    )).scalar_one()
    assert raw.startswith(PREFIX)

    db.expire_all()
    loaded = (await db.execute(select(User).where(User.handle == "phone_user"))).scalar_one()
    assert loaded.phone_number == "+919876543210"


@pytest.mark.asyncio
async def test_delete_me_anonymises_and_revokes_seats(db):
    author = User(handle="del_author", email="del_author@t.dev")
    juror = User(
        handle="del_juror",
        email="del_juror@t.dev",
        phone_number="+919876543210",
        privy_id="did:privy:test",
        wallet_address="0xabc",
    )
    db.add_all([author, juror])
    await db.flush()

    commitment = Commitment(
        author_id=author.id,
        title="Delete me safely",
        measurable_condition="12 checks are signed off",
        deadline=datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(days=5),
        content_hash="a" * 64,
        status=CommitmentStatus.IN_VERIFICATION,
        category="personal",
    )
    db.add(commitment)
    await db.flush()
    db.add(CommitmentJuror(
        commitment_id=commitment.id,
        juror_id=juror.id,
        invite_status="accepted",
    ))
    db.add(Vote(
        commitment_id=commitment.id,
        juror_id=juror.id,
        vote=VoteChoice.MET,
    ))
    db.add(SavedCommitment(user_id=juror.id, commitment_id=commitment.id))
    db.add(Notification(
        user_id=juror.id,
        type=NotificationType.INVITE,
        message="hello",
    ))
    await db.commit()

    await delete_me(db=db, current_user=juror)
    await db.refresh(juror)

    assert juror.deleted_at is not None
    assert juror.email.endswith("@deleted.invalid")
    assert juror.handle.startswith("deleted_")
    assert juror.privy_id is None
    assert juror.wallet_address is None
    assert juror.phone_number is None
    assert juror.is_suspended is True

    seat = (await db.execute(
        select(CommitmentJuror).where(CommitmentJuror.juror_id == juror.id)
    )).scalar_one()
    assert seat.invite_status == "revoked"
    vote = (await db.execute(select(Vote).where(Vote.juror_id == juror.id))).scalar_one()
    assert vote.voided_at is not None
    assert vote.void_reason == "account_deleted"

    assert (await db.execute(
        select(SavedCommitment).where(SavedCommitment.user_id == juror.id)
    )).first() is None
    assert (await db.execute(
        select(Notification).where(Notification.user_id == juror.id)
    )).first() is None


@pytest.mark.asyncio
async def test_export_me_contains_own_data(db):
    user = User(handle="export_user", email="export@t.dev", phone_number="+919876543210")
    db.add(user)
    await db.flush()
    commitment = Commitment(
        author_id=user.id,
        title="Export this",
        measurable_condition="One export file is produced",
        deadline=datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(days=3),
        content_hash="b" * 64,
        category="personal",
    )
    db.add(commitment)
    await db.commit()

    response = await export_me(db=db, current_user=user)
    assert response.headers["content-disposition"].startswith("attachment")
    import json

    body = json.loads(response.body)
    assert body["user"]["handle"] == "export_user"
    assert body["user"]["phone_number"] == "+919876543210"
    assert body["commitments"][0]["title"] == "Export this"
    assert "votes" in body and "reputation_events" in body


def _request(host: str, forwarded: str | None):
    headers = {"x-forwarded-for": forwarded} if forwarded else {}
    return SimpleNamespace(client=SimpleNamespace(host=host), headers=headers)


def test_client_ip_ignores_spoofed_header_without_trusted_proxy():
    request = _request("10.0.0.5", "1.2.3.4")
    assert client_ip(request, 0) == "10.0.0.5"


def test_client_ip_uses_last_entry_for_one_proxy():
    request = _request("10.0.0.5", "203.0.113.9, 198.51.100.7")
    assert client_ip(request, 1) == "198.51.100.7"


def test_client_ip_uses_second_last_entry_for_two_proxies():
    request = _request("10.0.0.5", "203.0.113.9, 198.51.100.7")
    assert client_ip(request, 2) == "203.0.113.9"


def test_client_ip_falls_back_when_header_is_short():
    request = _request("10.0.0.5", None)
    assert client_ip(request, 2) == "10.0.0.5"
