"""Shared FastAPI dependencies: bearer authentication and role checks."""

from __future__ import annotations

from uuid import UUID

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from app.core.database import get_db
from app.core.security import decode_access_token
from app.models import User
from app.models.enums import UserRole

bearer_scheme = HTTPBearer(auto_error=False)

_CREDENTIALS_ERROR = "Invalid or expired token"


def _unauthorized(detail: str = _CREDENTIALS_ERROR) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=detail,
        headers={"WWW-Authenticate": "Bearer"},
    )


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> User:
    """Resolve the authenticated user from a bearer token.

    The token only identifies the pair ``(user_id, tenant_id)``; the row is
    re-read so revoked users or deactivated tenants stop working immediately.
    """
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise _unauthorized("Missing bearer token")

    try:
        payload = decode_access_token(credentials.credentials)
    except jwt.PyJWTError as exc:
        raise _unauthorized() from exc

    try:
        user_id = UUID(str(payload["sub"]))
        tenant_id = UUID(str(payload["tenant_id"]))
    except (KeyError, TypeError, ValueError) as exc:
        raise _unauthorized() from exc

    user = await db.scalar(
        select(User)
        .options(joinedload(User.tenant))
        .where(User.id == user_id, User.tenant_id == tenant_id)
    )
    if user is None or user.tenant is None or not user.tenant.is_active:
        raise _unauthorized()

    return user


def require_role(*allowed_roles: UserRole):
    """Dependency factory: only the listed roles may proceed."""
    if not allowed_roles:  # pragma: no cover - programming error
        raise ValueError("require_role needs at least one role")
    allowed = set(allowed_roles)

    async def _require_role(current_user: User = Depends(get_current_user)) -> User:
        if current_user.role not in allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient permissions",
            )
        return current_user

    return _require_role
