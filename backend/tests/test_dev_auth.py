"""Dev-auth safety: explicit env flag only, never in production."""

from __future__ import annotations

import os
import sys
import uuid

import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.database import Base
from sqlalchemy.dialects.postgresql import JSONB

JSONB.cache_ok = True


@pytest.fixture(scope="session", autouse=True)
def _sqlite_compat():
    from sqlalchemy import JSON, DefaultClause, text as sa_text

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


from app.auth import _dev_user
from app.config import (
    Settings,
    dev_auth_enabled,
    ensure_safe_runtime,
    runtime_environment,
)
from app.models.user import User


@pytest_asyncio.fixture
async def db():
    engine = create_async_engine("sqlite+aiosqlite://")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    maker = async_sessionmaker(engine, expire_on_commit=False)
    async with maker() as session:
        yield session
    await engine.dispose()


def test_dev_auth_defaults_to_false():
    settings = Settings(dev_auth=False)
    assert settings.dev_auth is False
    assert dev_auth_enabled(settings) is False


def test_setting_alone_is_not_enough(monkeypatch):
    monkeypatch.delenv("VOUCH_DEV_AUTH", raising=False)
    assert dev_auth_enabled(Settings(dev_auth=True)) is False


def test_explicit_env_flag_enables_dev_auth(monkeypatch):
    settings = Settings(dev_auth=True)
    monkeypatch.setenv("VOUCH_DEV_AUTH", "true")
    assert dev_auth_enabled(settings) is True
    monkeypatch.setenv("VOUCH_DEV_AUTH", "0")
    assert dev_auth_enabled(settings) is False


def test_startup_fails_when_dev_auth_is_set_in_production(monkeypatch):
    monkeypatch.setenv("VOUCH_DEV_AUTH", "true")
    monkeypatch.setenv("VOUCH_ENV", "production")
    settings = Settings(dev_auth=True, environment="development")
    assert runtime_environment(settings) == "production"
    with pytest.raises(RuntimeError):
        ensure_safe_runtime(settings)


def test_startup_allows_dev_auth_in_development(monkeypatch):
    monkeypatch.setenv("VOUCH_DEV_AUTH", "true")
    monkeypatch.setenv("VOUCH_ENV", "development")
    ensure_safe_runtime(Settings(dev_auth=True))


@pytest.mark.asyncio
async def test_app_startup_rejects_dev_auth_in_production(monkeypatch):
    import app.main as main_module

    monkeypatch.setenv("VOUCH_DEV_AUTH", "true")
    monkeypatch.setenv("VOUCH_ENV", "production")
    monkeypatch.setattr(
        main_module,
        "get_settings",
        lambda: Settings(dev_auth=True, environment="production"),
    )
    with pytest.raises(RuntimeError):
        async with main_module.lifespan(main_module.app):
            pass


@pytest.mark.asyncio
async def test_dev_user_needs_the_env_flag(db, monkeypatch):
    user = User(
        handle=f"dev{uuid.uuid4().hex[:6]}",
        email=f"dev{uuid.uuid4().hex[:6]}@t.dev",
    )
    db.add(user)
    await db.commit()

    monkeypatch.setattr(
        "app.auth.get_settings",
        lambda: Settings(dev_auth=True, environment="development"),
    )
    monkeypatch.delenv("VOUCH_DEV_AUTH", raising=False)
    assert await _dev_user(user.handle, db) is None

    monkeypatch.setenv("VOUCH_DEV_AUTH", "true")
    resolved = await _dev_user(user.handle, db)
    assert resolved is not None
    assert resolved.id == user.id


@pytest.mark.asyncio
async def test_dev_user_is_off_in_production(db, monkeypatch):
    user = User(
        handle=f"dev{uuid.uuid4().hex[:6]}",
        email=f"dev{uuid.uuid4().hex[:6]}@t.dev",
    )
    db.add(user)
    await db.commit()

    monkeypatch.setattr(
        "app.auth.get_settings",
        lambda: Settings(dev_auth=True, environment="development"),
    )
    monkeypatch.setenv("VOUCH_DEV_AUTH", "true")
    monkeypatch.setenv("VOUCH_ENV", "production")
    assert await _dev_user(user.handle, db) is None

    monkeypatch.setenv("VOUCH_ENV", "development")
    resolved = await _dev_user(user.handle, db)
    assert resolved is not None
    assert resolved.id == user.id
