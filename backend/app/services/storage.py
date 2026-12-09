"""S3-compatible object storage helpers (pre-signed uploads/downloads).

URLs are signed locally by boto3; nothing here talks to the network, so these
helpers stay cheap inside a request. The client is cached because SigV4 signing
is deterministic and building it repeatedly is wasteful.
"""

from __future__ import annotations

from functools import lru_cache

import boto3
from botocore.client import Config
from botocore.exceptions import BotoCoreError, ClientError

from app.core.config import settings

UPLOAD_URL_TTL_SECONDS = 300
DOWNLOAD_URL_TTL_SECONDS = 900


class StorageError(RuntimeError):
    """Raised when a URL cannot be signed or storage is misconfigured."""


@lru_cache(maxsize=1)
def get_s3_client():
    try:
        return boto3.client(
            "s3",
            endpoint_url=settings.s3_endpoint_url,
            aws_access_key_id=settings.s3_access_key,
            aws_secret_access_key=settings.s3_secret_key,
            region_name=settings.s3_region,
            config=Config(signature_version="s3v4"),
        )
    except (BotoCoreError, ValueError) as exc:  # pragma: no cover - bad config
        raise StorageError("cannot create S3 client") from exc


def generate_presigned_upload(
    s3_key: str,
    content_type: str,
    expires_in: int = UPLOAD_URL_TTL_SECONDS,
) -> str:
    """Return a PUT URL that only accepts the given ``Content-Type``."""
    try:
        return get_s3_client().generate_presigned_url(
            "put_object",
            Params={
                "Bucket": settings.s3_bucket_name,
                "Key": s3_key,
                "ContentType": content_type,
            },
            ExpiresIn=expires_in,
        )
    except (BotoCoreError, ClientError, ValueError) as exc:
        raise StorageError("cannot sign upload URL") from exc


def generate_presigned_download(
    s3_key: str,
    expires_in: int = DOWNLOAD_URL_TTL_SECONDS,
) -> str:
    """Return a GET URL for an existing object."""
    try:
        return get_s3_client().generate_presigned_url(
            "get_object",
            Params={"Bucket": settings.s3_bucket_name, "Key": s3_key},
            ExpiresIn=expires_in,
        )
    except (BotoCoreError, ClientError, ValueError) as exc:
        raise StorageError("cannot sign download URL") from exc
