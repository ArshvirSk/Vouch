"""Application-level encryption for stored phone numbers.

The database is hosted, so a leaked dump must not expose raw phone numbers.
The key comes from VOUCH_PHONE_ENCRYPTION_KEY; when that is empty it is
derived from VOUCH_SECRET_KEY so local development needs no extra setting.

Values written before this change are plain text. They are read unchanged and
encrypted by the migration (or on the next write), so old rows keep working.
"""

import base64
import hashlib

from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy import String, TypeDecorator

from app.config import get_settings

PREFIX = "enc:v1:"


def _fernet() -> Fernet:
    settings = get_settings()
    material = settings.phone_encryption_key or settings.secret_key
    digest = hashlib.sha256(material.encode("utf-8")).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def is_encrypted(value: str | None) -> bool:
    return bool(value) and value.startswith(PREFIX)


def encrypt_phone(value: str | None) -> str | None:
    if value is None or not value.strip():
        return None
    if is_encrypted(value):
        return value
    return PREFIX + _fernet().encrypt(value.encode("utf-8")).decode("ascii")


def decrypt_phone(value: str | None) -> str | None:
    if value is None:
        return None
    if not is_encrypted(value):
        return value
    try:
        return _fernet().decrypt(value[len(PREFIX):].encode("ascii")).decode("utf-8")
    except InvalidToken:
        # A rotated key cannot read the old value. Treat it as unset instead of
        # failing every profile read.
        return None


class EncryptedString(TypeDecorator):
    """A String column that encrypts on write and decrypts on read."""

    impl = String(255)
    cache_ok = True

    def process_bind_param(self, value, dialect):
        return encrypt_phone(value)

    def process_result_value(self, value, dialect):
        return decrypt_phone(value)
