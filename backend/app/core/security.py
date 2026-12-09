"""Security primitives: bot-token encryption, JWTs and Bale initData checks.

Three independent concerns live here so that routers stay thin:

* Fernet symmetric encryption for per-tenant Bale bot tokens at rest.
* HS256 access tokens issued to Mini App users after a verified login.
* Bale Mini App ``initData`` verification (HMAC-SHA256 over a signed query
  string), implemented against the documented algorithm.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import time
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import parse_qsl
from uuid import UUID

import jwt
from cryptography.fernet import Fernet, InvalidToken

from app.core.config import settings

# Hard caps that keep hashing/parsing costs bounded for hostile input.
MAX_INIT_DATA_BYTES = 16 * 1024
MAX_INIT_DATA_FIELDS = 64
CLOCK_SKEW_SECONDS = 30


class SecurityConfigError(RuntimeError):
    """Raised when the server is missing or misconfigured security settings."""


class TokenDecryptionError(ValueError):
    """Raised when a stored ciphertext cannot be decrypted with the current key."""


class InitDataVerificationError(ValueError):
    """Raised when Bale Mini App initData fails validation."""


# ---------------------------------------------------------------------------
# Bot token encryption
# ---------------------------------------------------------------------------


def _fernet() -> Fernet:
    key = settings.token_encryption_key
    if not key:
        raise SecurityConfigError("TOKEN_ENCRYPTION_KEY is not configured")
    try:
        return Fernet(key.encode("ascii"))
    except (ValueError, TypeError) as exc:
        raise SecurityConfigError(
            "TOKEN_ENCRYPTION_KEY is not a valid Fernet key"
        ) from exc


def encrypt_bot_token(plain: str) -> str:
    """Encrypt a bot token for storage in ``tenants.bale_bot_token_encrypted``."""
    if not plain:
        raise ValueError("bot token must not be empty")
    return _fernet().encrypt(plain.encode("utf-8")).decode("ascii")


def decrypt_bot_token(cipher: str) -> str:
    """Decrypt a stored bot token, raising ``TokenDecryptionError`` on failure."""
    if not cipher:
        raise TokenDecryptionError("no encrypted bot token configured")
    try:
        return _fernet().decrypt(cipher.encode("ascii")).decode("utf-8")
    except (InvalidToken, ValueError, TypeError, UnicodeDecodeError) as exc:
        raise TokenDecryptionError("cannot decrypt stored bot token") from exc


# ---------------------------------------------------------------------------
# JWT access tokens
# ---------------------------------------------------------------------------


def create_access_token(
    user_id: UUID,
    tenant_id: UUID,
    role: str,
    *,
    expires_minutes: int | None = None,
) -> str:
    """Issue a signed access token for a Mini App user."""
    if not settings.jwt_secret_key:
        raise SecurityConfigError("JWT_SECRET_KEY is not configured")
    now = datetime.now(timezone.utc)
    ttl = settings.jwt_expire_minutes if expires_minutes is None else expires_minutes
    payload = {
        "sub": str(user_id),
        "tenant_id": str(tenant_id),
        "role": role,
        "iat": now,
        "exp": now + timedelta(minutes=ttl),
    }
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> dict[str, Any]:
    """Decode and verify a token. Raises ``jwt.PyJWTError`` when invalid."""
    return jwt.decode(
        token,
        settings.jwt_secret_key,
        algorithms=[settings.jwt_algorithm],
        options={"require": ["exp", "iat", "sub", "tenant_id"]},
    )


# ---------------------------------------------------------------------------
# Bale Mini App initData
# ---------------------------------------------------------------------------


def _parse_init_data(init_data: str) -> dict[str, str]:
    if not isinstance(init_data, str) or not init_data.strip():
        raise InitDataVerificationError("initData is empty")

    raw = init_data.strip()
    if len(raw.encode("utf-8")) > MAX_INIT_DATA_BYTES:
        raise InitDataVerificationError("initData is too large")

    try:
        pairs = parse_qsl(
            raw,
            keep_blank_values=True,
            strict_parsing=True,
            max_num_fields=MAX_INIT_DATA_FIELDS,
        )
    except ValueError as exc:
        raise InitDataVerificationError("initData is not a valid query string") from exc

    keys = [key for key, _ in pairs]
    if len(keys) != len(set(keys)):
        raise InitDataVerificationError("initData contains duplicate keys")

    return dict(pairs)


def verify_bale_init_data(
    init_data: str,
    bot_token: str,
    max_age_seconds: int = 300,
) -> dict[str, Any]:
    """Verify a Bale Mini App ``initData`` query string.

    Returns the validated user profile (``id``, ``first_name``, ``last_name``,
    ``username``) and raises :class:`InitDataVerificationError` on any failure.

    The signature is HMAC-SHA256 over the alphabetically sorted ``key=value``
    pairs (excluding ``hash``), keyed by
    ``HMAC-SHA256(b"WebAppData", bot_token)``. Values are hashed exactly as they
    arrive, after URL-decoding — never re-serialized.
    """
    if not bot_token:
        raise InitDataVerificationError("tenant has no bot token configured")

    fields = _parse_init_data(init_data)

    received_hash = fields.pop("hash", "")
    if not received_hash:
        raise InitDataVerificationError("initData is missing the hash field")
    if len(received_hash) != 64:
        raise InitDataVerificationError("initData hash is malformed")

    data_check_string = "\n".join(
        f"{key}={fields[key]}" for key in sorted(fields)
    )
    secret_key = hmac.new(
        b"WebAppData", bot_token.encode("utf-8"), hashlib.sha256
    ).digest()
    expected_hash = hmac.new(
        secret_key, data_check_string.encode("utf-8"), hashlib.sha256
    ).hexdigest()

    if not hmac.compare_digest(expected_hash, received_hash.lower()):
        raise InitDataVerificationError("initData signature is invalid")

    auth_date_raw = fields.get("auth_date")
    if not auth_date_raw:
        raise InitDataVerificationError("initData is missing auth_date")
    try:
        auth_date = int(auth_date_raw)
    except (TypeError, ValueError) as exc:
        raise InitDataVerificationError("auth_date must be an integer") from exc

    now = int(time.time())
    if auth_date > now + CLOCK_SKEW_SECONDS:
        raise InitDataVerificationError("auth_date is in the future")
    if now - auth_date > max_age_seconds:
        raise InitDataVerificationError("initData has expired")

    user_raw = fields.get("user")
    if not user_raw:
        raise InitDataVerificationError("initData is missing the user field")
    try:
        user = json.loads(user_raw)
    except json.JSONDecodeError as exc:
        raise InitDataVerificationError("user field is not valid JSON") from exc
    if not isinstance(user, dict):
        raise InitDataVerificationError("user field must be a JSON object")

    user_id = user.get("id")
    if isinstance(user_id, bool) or not isinstance(user_id, int):
        raise InitDataVerificationError("user.id must be an integer")

    return {
        "id": user_id,
        "first_name": user.get("first_name"),
        "last_name": user.get("last_name"),
        "username": user.get("username"),
    }
