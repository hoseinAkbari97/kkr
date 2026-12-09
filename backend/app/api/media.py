"""Media upload endpoints backed by S3 pre-signed URLs."""

from __future__ import annotations

from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel

from app.api.deps import get_current_user
from app.models import User
from app.models.enums import UserRole
from app.services.storage import (
    UPLOAD_URL_TTL_SECONDS,
    StorageError,
    generate_presigned_upload,
)

router = APIRouter(prefix="/api/v1/media", tags=["media"])

CONTENT_TYPE_EXTENSIONS = {
    "image/jpeg": "jpg",
    "image/png": "png",
    "image/webp": "webp",
}


class PresignUploadRequest(BaseModel):
    purpose: Literal["mistake_photo", "drill_asset"]
    content_type: Literal["image/jpeg", "image/png", "image/webp"]


class PresignUploadResponse(BaseModel):
    s3_key: str
    upload_url: str
    headers: dict[str, str]
    expires_in: int


def _object_key(purpose: str, user: User, content_type: str) -> str:
    ext = CONTENT_TYPE_EXTENSIONS[content_type]
    if purpose == "mistake_photo":
        return (
            f"tenants/{user.tenant_id}/users/{user.id}/mistakes/"
            f"{uuid4().hex}.{ext}"
        )
    return f"tenants/{user.tenant_id}/drills/{uuid4().hex}.{ext}"


@router.post("/presign-upload", response_model=PresignUploadResponse)
async def presign_upload(
    payload: PresignUploadRequest,
    current_user: User = Depends(get_current_user),
) -> PresignUploadResponse:
    """Issue a short-lived PUT URL for a tenant-scoped image object."""
    if payload.purpose == "drill_asset" and current_user.role not in (
        UserRole.TEACHER,
        UserRole.ADMIN,
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only teachers and admins may upload drill assets",
        )

    s3_key = _object_key(payload.purpose, current_user, payload.content_type)
    try:
        upload_url = generate_presigned_upload(
            s3_key,
            payload.content_type,
            expires_in=UPLOAD_URL_TTL_SECONDS,
        )
    except StorageError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Object storage is not available",
        ) from exc

    return PresignUploadResponse(
        s3_key=s3_key,
        upload_url=upload_url,
        headers={"Content-Type": payload.content_type},
        expires_in=UPLOAD_URL_TTL_SECONDS,
    )
