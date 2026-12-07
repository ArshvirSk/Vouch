"""Privy JWT authentication utilities.

Validates JWT tokens issued by Privy using their JWKS public keys.
"""

import logging

import jwt
from jwt import PyJWKClient
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.config import get_settings
from app.database import get_db
from app.models.user import User

logger = logging.getLogger(__name__)

security = HTTPBearer()
optional_security = HTTPBearer(auto_error=False)

# Lazily instantiate the JWKS client to ensure settings are loaded
_jwks_client = None


def get_jwks_client() -> PyJWKClient:
    global _jwks_client
    if _jwks_client is None:
        settings = get_settings()
        jwks_url = f"https://auth.privy.io/api/v1/apps/{settings.privy_app_id}/jwks.json"
        _jwks_client = PyJWKClient(jwks_url)
    return _jwks_client


def _decode_token(token: str) -> dict:
    """Verify a Privy JWT and return its claims. Raises HTTPException."""
    settings = get_settings()
    if not settings.privy_app_id:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="PRIVY_APP_ID not configured in backend.",
        )

    try:
        signing_key = get_jwks_client().get_signing_key_from_jwt(token)
        return jwt.decode(
            token,
            signing_key.key,
            algorithms=["ES256"],
            audience=settings.privy_app_id,
            issuer="privy.io",
        )
    except jwt.PyJWKClientError as e:
        logger.warning("Unable to fetch Privy JWKS: %s", e)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Unable to verify identity provider keys.",
        )
    except jwt.ExpiredSignatureError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token has expired",
        )
    except jwt.InvalidTokenError as e:
        logger.warning("Invalid Privy token: %s", e)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token",
        )


async def _user_for_token(token: str, db: AsyncSession) -> User:
    payload = _decode_token(token)

    # The subject claim 'sub' contains the Privy DID (did:privy:...)
    privy_id = payload.get("sub")
    if not privy_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token missing subject claim",
        )

    result = await db.execute(select(User).where(User.privy_id == privy_id))
    user = result.scalar_one_or_none()
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found in local database (needs sync)",
        )
    return user


async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: AsyncSession = Depends(get_db),
) -> User:
    """Extract and validate the current user from a Privy JWT."""
    return await _user_for_token(credentials.credentials, db)


async def get_optional_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(optional_security),
    db: AsyncSession = Depends(get_db),
) -> User | None:
    """Return the authenticated user when a token is present, else None.

    Used by public read endpoints that need to personalise a field (e.g.
    "has this user already joined the jury pool?") without requiring login.
    """
    if credentials is None:
        return None
    return await _user_for_token(credentials.credentials, db)


async def require_moderator(current_user: User = Depends(get_current_user)) -> User:
    """Guard for moderation endpoints (Phase 4 review tooling).

    A user is a moderator if they carry the is_moderator flag or their handle
    is listed in VOUCH_MODERATOR_HANDLES (comma-separated env bootstrap list,
    used to promote the first moderators before any flag exists in the DB).
    """
    settings = get_settings()
    bootstrap_handles = {
        h.strip() for h in settings.moderator_handles.split(",") if h.strip()
    }
    if not current_user.is_moderator and current_user.handle not in bootstrap_handles:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Moderator access required",
        )
    return current_user
