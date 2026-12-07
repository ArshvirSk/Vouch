import logging

import jwt
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.database import get_db
from app.models.user import User
from app.config import get_settings
from app.auth import security, get_jwks_client

router = APIRouter(prefix="/auth", tags=["auth"])
logger = logging.getLogger(__name__)


class SyncRequest(BaseModel):
    handle: str = Field(
        ...,
        min_length=3,
        max_length=30,
        pattern=r"^[A-Za-z0-9_.-]+$",
        description="Public handle. Claimed only when the Privy identity is new.",
    )
    email: str | None = None
    wallet_address: str | None = None


class SyncResponse(BaseModel):
    user_id: str
    handle: str


def _verify_privy_token(token: str) -> dict:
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


@router.post("/sync", response_model=SyncResponse)
async def sync_user(
    request: SyncRequest,
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: AsyncSession = Depends(get_db),
):
    """Sync a verified Privy identity to a local user row.

    Security: the only identity we trust is the verified JWT's `sub` claim.
    The request body's email/wallet are treated as *new profile data* for a
    brand-new user — they are never used to locate and re-bind an existing
    account. Previously, matching on client-supplied email/wallet let anyone
    who knew a victim's email attach their own Privy identity to that account.
    """
    payload = _verify_privy_token(credentials.credentials)

    privy_id = payload.get("sub")
    if not privy_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token missing subject claim",
        )

    # Returning user — the JWT subject is the only lookup key.
    result = await db.execute(select(User).where(User.privy_id == privy_id))
    existing = result.scalar_one_or_none()
    if existing:
        return SyncResponse(user_id=str(existing.id), handle=existing.handle)

    # New identity. Refuse collisions instead of silently taking over an
    # existing account; the owner must sign in with the original provider.
    if request.email:
        email_taken = await db.execute(select(User.id).where(User.email == request.email))
        if email_taken.scalar_one_or_none():
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="An account with this email already exists. Sign in with the original method.",
            )

    if request.wallet_address:
        wallet_taken = await db.execute(
            select(User.id).where(User.wallet_address == request.wallet_address)
        )
        if wallet_taken.scalar_one_or_none():
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="This wallet is already linked to another account.",
            )

    handle_taken = await db.execute(select(User.id).where(User.handle == request.handle))
    if handle_taken.scalar_one_or_none():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Handle already taken")

    user = User(
        handle=request.handle,
        email=request.email or f"{privy_id}@privy.vouch.app",
        wallet_address=request.wallet_address,
        privy_id=privy_id,
        auth_provider="privy",
    )
    db.add(user)
    try:
        await db.commit()
    except Exception:
        await db.rollback()
        logger.exception("Failed to create user for privy id %s", privy_id)
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Could not create account with those details.",
        )

    return SyncResponse(user_id=str(user.id), handle=user.handle)
