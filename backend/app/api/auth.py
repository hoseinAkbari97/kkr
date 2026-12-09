"""Mini App authentication: exchange Bale initData for a JWT."""

from __future__ import annotations

from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.config import settings
from app.core.database import get_db
from app.core.security import (
    InitDataVerificationError,
    SecurityConfigError,
    TokenDecryptionError,
    create_access_token,
    decrypt_bot_token,
    verify_bale_init_data,
)
from app.models import Tenant, User
from app.models.enums import UserRole

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])


class BaleMiniAppLogin(BaseModel):
    tenant_slug: str = Field(min_length=1, max_length=64)
    init_data: str = Field(min_length=1)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    tenant_id: UUID
    bale_user_id: int | None
    full_name: str
    role: UserRole


class TokenResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    user: UserOut


class MeResponse(BaseModel):
    user: UserOut
    tenant_slug: str


def _display_name(profile: dict) -> str:
    parts = [profile.get("first_name"), profile.get("last_name")]
    name = " ".join(part.strip() for part in parts if part and part.strip())
    if name:
        return name[:255]
    username = profile.get("username")
    if username:
        return str(username)[:255]
    return f"Bale user {profile['id']}"


@router.post("/bale-miniapp", response_model=TokenResponse)
async def bale_miniapp_login(
    payload: BaleMiniAppLogin,
    db: AsyncSession = Depends(get_db),
) -> TokenResponse:
    """Verify Mini App initData and issue an access token.

    Creates the tenant-local user on first login and refreshes their display
    name on subsequent ones.
    """
    tenant = await db.scalar(
        select(Tenant).where(
            Tenant.slug == payload.tenant_slug,
            Tenant.is_active.is_(True),
        )
    )
    if tenant is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Tenant not found or inactive",
        )
    if not tenant.bale_bot_token_encrypted:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Tenant has no Bale bot configured",
        )

    try:
        bot_token = decrypt_bot_token(tenant.bale_bot_token_encrypted)
    except (TokenDecryptionError, SecurityConfigError) as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Tenant bot token cannot be decrypted",
        ) from exc

    try:
        profile = verify_bale_init_data(
            payload.init_data,
            bot_token,
            max_age_seconds=settings.init_data_max_age_seconds,
        )
    except InitDataVerificationError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Invalid initData: {exc}",
        ) from exc

    full_name = _display_name(profile)
    user = await db.scalar(
        select(User).where(
            User.tenant_id == tenant.id,
            User.bale_user_id == profile["id"],
        )
    )
    if user is None:
        user = User(
            tenant_id=tenant.id,
            bale_user_id=profile["id"],
            full_name=full_name,
            role=UserRole.STUDENT,
        )
        db.add(user)
    elif user.full_name != full_name:
        user.full_name = full_name

    await db.commit()
    await db.refresh(user)

    access_token = create_access_token(user.id, tenant.id, user.role.value)
    return TokenResponse(access_token=access_token, user=UserOut.model_validate(user))


@router.get("/me", response_model=MeResponse)
async def read_current_user(
    current_user: User = Depends(get_current_user),
) -> MeResponse:
    """Return the authenticated user and the tenant they belong to."""
    return MeResponse(
        user=UserOut.model_validate(current_user),
        tenant_slug=current_user.tenant.slug,
    )
