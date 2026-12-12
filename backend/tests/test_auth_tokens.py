"""Tests for the Privy token check in `app.auth`.

Privy signs with ES256, and `_decode_token` accepts that algorithm only, so a
valid token needs an EC P-256 key rather than an RSA one. The key pair is made
here and the JWKS lookup is replaced, so no network call is made.
"""

import time
from types import SimpleNamespace

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi import HTTPException

from app import auth

APP_ID = "cl_test_app_id_0000000000"


class FakeJwksClient:
    """Stands in for PyJWKClient; the key is already in hand."""

    def __init__(self, public_key):
        self.public_key = public_key
        self.lookups = 0

    def get_signing_key_from_jwt(self, token: str):
        self.lookups += 1
        return SimpleNamespace(key=self.public_key)


@pytest.fixture
def signing_key(monkeypatch):
    """A local P-256 key, wired into `_decode_token` with a patched JWKS."""
    private_key = ec.generate_private_key(ec.SECP256R1())
    monkeypatch.setattr(auth, "get_settings", lambda: SimpleNamespace(privy_app_id=APP_ID))
    monkeypatch.setattr(
        auth, "get_jwks_client", lambda: FakeJwksClient(private_key.public_key())
    )
    return private_key


def make_token(
    private_key,
    *,
    sub: str = "did:privy:test",
    aud: str = APP_ID,
    expires_in: int = 300,
    issuer: str = "privy.io",
) -> str:
    now = int(time.time())
    return jwt.encode(
        {
            "sub": sub,
            "iss": issuer,
            "aud": aud,
            "iat": now,
            "exp": now + expires_in,
        },
        private_key,
        algorithm="ES256",
        headers={"kid": "test-key"},
    )


def test_a_valid_token_is_accepted(signing_key):
    payload = auth._decode_token(make_token(signing_key))
    assert payload["sub"] == "did:privy:test"
    assert payload["aud"] == APP_ID


def test_a_token_with_a_bad_signature_is_refused(signing_key):
    other_key = ec.generate_private_key(ec.SECP256R1())
    token = make_token(other_key)

    with pytest.raises(HTTPException) as exc:
        auth._decode_token(token)
    assert exc.value.status_code == 401
    assert exc.value.detail == "Invalid token"


def test_an_expired_token_is_refused(signing_key):
    token = make_token(signing_key, expires_in=-60)

    with pytest.raises(HTTPException) as exc:
        auth._decode_token(token)
    assert exc.value.status_code == 401
    assert exc.value.detail == "Token has expired"


def test_a_token_for_another_app_is_refused(signing_key):
    token = make_token(signing_key, aud="cl_another_app_000000000")

    with pytest.raises(HTTPException) as exc:
        auth._decode_token(token)
    assert exc.value.status_code == 401
    assert exc.value.detail == "Invalid token"
