"""Phase 2 tests: token encryption, initData, Mini App login, Bale webhook."""

from __future__ import annotations

import hashlib
import hmac
import json
import time
from urllib.parse import parse_qsl, urlencode
from uuid import uuid4

import pytest
import pytest_asyncio
from cryptography.fernet import Fernet
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select

from app.core.config import settings
from app.core.database import get_db
from app.core.security import (
    InitDataVerificationError,
    TokenDecryptionError,
    create_access_token,
    decode_access_token,
    decrypt_bot_token,
    encrypt_bot_token,
    verify_bale_init_data,
)
from app.main import app
from app.models import Tenant, User
from app.models.enums import UserRole

BOT_TOKEN = "123456:phase2-test-bot-token"
SECRET_HEADER = "X-Bale-Bot-Api-Secret-Token"

USER_PROFILE = {
    "id": 555001,
    "first_name": "Sara",
    "last_name": "Ahmadi",
    "username": "sara_a",
}


# ---------------------------------------------------------------------------
# Fixtures and helpers
# ---------------------------------------------------------------------------


@pytest.fixture
def fernet_key(monkeypatch):
    key = Fernet.generate_key().decode()
    monkeypatch.setattr(settings, "token_encryption_key", key)
    return key


@pytest.fixture
def jwt_settings(monkeypatch):
    monkeypatch.setattr(
        settings, "jwt_secret_key", "phase2-test-jwt-secret-32-bytes-or-longer"
    )
    monkeypatch.setattr(settings, "jwt_algorithm", "HS256")
    monkeypatch.setattr(settings, "jwt_expire_minutes", 60)


@pytest_asyncio.fixture
async def api_client(db_session):
    async def _override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = _override_get_db
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        yield client
    app.dependency_overrides.clear()


async def create_tenant(
    db_session,
    *,
    slug: str | None = None,
    bot_token: str | None = BOT_TOKEN,
    webhook_secret: str | None = None,
) -> Tenant:
    tenant = Tenant(
        slug=slug or f"acme-{uuid4().hex[:8]}",
        name="Acme",
        bale_bot_token_encrypted=(
            encrypt_bot_token(bot_token) if bot_token is not None else None
        ),
        bale_bot_username="acme_bot",
        bale_webhook_secret=webhook_secret,
    )
    db_session.add(tenant)
    await db_session.flush()
    return tenant


def sign_init_data(
    bot_token: str,
    *,
    user: dict | None = None,
    auth_date: int | None = None,
) -> str:
    """Build a correctly signed initData query string for tests."""
    fields = {
        "auth_date": str(int(time.time()) if auth_date is None else auth_date),
        "query_id": "AAH-phase2-test",
        "user": json.dumps(
            user or USER_PROFILE, separators=(",", ":"), ensure_ascii=False
        ),
    }
    data_check_string = "\n".join(f"{key}={fields[key]}" for key in sorted(fields))
    secret_key = hmac.new(
        b"WebAppData", bot_token.encode("utf-8"), hashlib.sha256
    ).digest()
    digest = hmac.new(
        secret_key, data_check_string.encode("utf-8"), hashlib.sha256
    ).hexdigest()
    return urlencode({**fields, "hash": digest})


# ---------------------------------------------------------------------------
# Token encryption
# ---------------------------------------------------------------------------


def test_fernet_round_trip(fernet_key):
    cipher = encrypt_bot_token(BOT_TOKEN)

    assert cipher != BOT_TOKEN
    assert decrypt_bot_token(cipher) == BOT_TOKEN


def test_fernet_rejects_tampered_ciphertext(fernet_key):
    cipher = encrypt_bot_token(BOT_TOKEN)
    tampered = cipher[:-4] + ("AAAA" if cipher[-4:] != "AAAA" else "BBBB")

    with pytest.raises(TokenDecryptionError):
        decrypt_bot_token(tampered)


def test_fernet_rejects_foreign_key(fernet_key, monkeypatch):
    cipher = encrypt_bot_token(BOT_TOKEN)
    monkeypatch.setattr(settings, "token_encryption_key", Fernet.generate_key().decode())

    with pytest.raises(TokenDecryptionError):
        decrypt_bot_token(cipher)


# ---------------------------------------------------------------------------
# initData verification
# ---------------------------------------------------------------------------


def test_valid_init_data_returns_profile(fernet_key):
    profile = verify_bale_init_data(sign_init_data(BOT_TOKEN), BOT_TOKEN)

    assert profile == USER_PROFILE


def test_init_data_rejects_wrong_bot_token(fernet_key):
    init_data = sign_init_data(BOT_TOKEN)

    with pytest.raises(InitDataVerificationError, match="signature"):
        verify_bale_init_data(init_data, "999:some-other-bot-token")


def test_init_data_rejects_tampered_user_payload(fernet_key):
    fields = dict(parse_qsl(sign_init_data(BOT_TOKEN)))
    fields["user"] = json.dumps({**USER_PROFILE, "id": 999999})
    tampered = urlencode(fields)

    with pytest.raises(InitDataVerificationError, match="signature"):
        verify_bale_init_data(tampered, BOT_TOKEN)


def test_init_data_rejects_tampered_hash(fernet_key):
    fields = dict(parse_qsl(sign_init_data(BOT_TOKEN)))
    fields["hash"] = "0" * 64

    with pytest.raises(InitDataVerificationError, match="signature"):
        verify_bale_init_data(urlencode(fields), BOT_TOKEN)


def test_init_data_rejects_expired_auth_date(fernet_key):
    init_data = sign_init_data(BOT_TOKEN, auth_date=int(time.time()) - 600)

    with pytest.raises(InitDataVerificationError, match="expired"):
        verify_bale_init_data(init_data, BOT_TOKEN, max_age_seconds=300)


def test_init_data_rejects_duplicate_keys(fernet_key):
    init_data = f"{sign_init_data(BOT_TOKEN)}&user={urlencode({'user': 'x'})[5:]}"

    with pytest.raises(InitDataVerificationError, match="duplicate"):
        verify_bale_init_data(init_data, BOT_TOKEN)


def test_init_data_rejects_oversized_input(fernet_key):
    oversized = "blob=" + ("a" * (16 * 1024 + 1))

    with pytest.raises(InitDataVerificationError, match="too large"):
        verify_bale_init_data(oversized, BOT_TOKEN)


# ---------------------------------------------------------------------------
# JWT helpers
# ---------------------------------------------------------------------------


def test_access_token_round_trip(jwt_settings):
    user_id, tenant_id = uuid4(), uuid4()

    token = create_access_token(user_id, tenant_id, "student")
    payload = decode_access_token(token)

    assert payload["sub"] == str(user_id)
    assert payload["tenant_id"] == str(tenant_id)
    assert payload["role"] == "student"


# ---------------------------------------------------------------------------
# POST /api/v1/auth/bale-miniapp and GET /api/v1/auth/me
# ---------------------------------------------------------------------------


async def test_miniapp_login_creates_then_reuses_user(
    api_client, db_session, fernet_key, jwt_settings
):
    tenant = await create_tenant(db_session)
    init_data = sign_init_data(BOT_TOKEN)

    first = await api_client.post(
        "/api/v1/auth/bale-miniapp",
        json={"tenant_slug": tenant.slug, "init_data": init_data},
    )
    assert first.status_code == 200, first.text
    body = first.json()
    assert body["token_type"] == "bearer"
    assert body["user"]["bale_user_id"] == USER_PROFILE["id"]
    assert body["user"]["full_name"] == "Sara Ahmadi"
    assert body["user"]["role"] == "student"
    assert body["user"]["tenant_id"] == str(tenant.id)

    token = body["access_token"]
    payload = decode_access_token(token)
    assert payload["sub"] == body["user"]["id"]

    user_count = await db_session.scalar(
        select(func.count())
        .select_from(User)
        .where(User.tenant_id == tenant.id, User.bale_user_id == USER_PROFILE["id"])
    )
    assert user_count == 1

    me = await api_client.get(
        "/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"}
    )
    assert me.status_code == 200, me.text
    assert me.json()["tenant_slug"] == tenant.slug
    assert me.json()["user"]["id"] == body["user"]["id"]

    # Second login with a renamed profile reuses the same row.
    renamed = {**USER_PROFILE, "first_name": "Sara", "last_name": "Karimi"}
    second = await api_client.post(
        "/api/v1/auth/bale-miniapp",
        json={"tenant_slug": tenant.slug, "init_data": sign_init_data(BOT_TOKEN, user=renamed)},
    )
    assert second.status_code == 200, second.text
    assert second.json()["user"]["id"] == body["user"]["id"]
    assert second.json()["user"]["full_name"] == "Sara Karimi"

    user_count = await db_session.scalar(
        select(func.count())
        .select_from(User)
        .where(User.tenant_id == tenant.id, User.bale_user_id == USER_PROFILE["id"])
    )
    assert user_count == 1


async def test_miniapp_login_rejects_init_data_signed_by_another_bot(
    api_client, db_session, fernet_key, jwt_settings
):
    tenant = await create_tenant(db_session)
    forged = sign_init_data("999:attacker-bot-token")

    response = await api_client.post(
        "/api/v1/auth/bale-miniapp",
        json={"tenant_slug": tenant.slug, "init_data": forged},
    )

    assert response.status_code == 401


async def test_miniapp_login_requires_configured_bot(
    api_client, db_session, fernet_key, jwt_settings
):
    tenant = await create_tenant(db_session, bot_token=None)

    response = await api_client.post(
        "/api/v1/auth/bale-miniapp",
        json={"tenant_slug": tenant.slug, "init_data": sign_init_data(BOT_TOKEN)},
    )

    assert response.status_code == 400


async def test_me_requires_valid_token(api_client, jwt_settings):
    response = await api_client.get(
        "/api/v1/auth/me", headers={"Authorization": "Bearer not-a-token"}
    )

    assert response.status_code == 401


# ---------------------------------------------------------------------------
# POST /webhooks/bale/{tenant_id}
# ---------------------------------------------------------------------------


def _start_update(bale_user_id: int = 555001) -> dict:
    return {
        "update_id": 1,
        "message": {
            "message_id": 10,
            "date": int(time.time()),
            "from": {
                "id": bale_user_id,
                "first_name": "Ali",
                "last_name": "Rezaei",
                "username": "ali_r",
            },
            "chat": {"id": bale_user_id, "type": "private"},
            "text": "/start",
        },
    }


@pytest.fixture
def sent_messages(monkeypatch):
    calls: list[dict] = []

    async def fake_send_message(self, chat_id, text, reply_markup=None):
        calls.append(
            {"chat_id": chat_id, "text": text, "reply_markup": reply_markup}
        )
        return {"ok": True, "result": {"message_id": 1}}

    monkeypatch.setattr(
        "app.api.webhooks.BaleClient.send_message", fake_send_message
    )
    return calls


async def test_webhook_start_upserts_user_and_sends_mini_app_button(
    api_client, db_session, fernet_key, sent_messages
):
    tenant = await create_tenant(db_session, webhook_secret="hook-secret")

    response = await api_client.post(
        f"/webhooks/bale/{tenant.id}",
        json=_start_update(),
        headers={SECRET_HEADER: "hook-secret"},
    )

    assert response.status_code == 200
    assert response.json() == {"ok": True}

    user = await db_session.scalar(
        select(User).where(
            User.tenant_id == tenant.id, User.bale_user_id == 555001
        )
    )
    assert user is not None
    assert user.full_name == "Ali Rezaei"
    assert user.role is UserRole.STUDENT

    assert len(sent_messages) == 1
    message = sent_messages[0]
    assert message["chat_id"] == 555001
    button = message["reply_markup"]["inline_keyboard"][0][0]
    assert button["web_app"]["url"] == (
        f"{settings.mini_app_base_url.rstrip('/')}/?tenant={tenant.slug}"
    )

    # A repeated /start must not create a second user.
    again = await api_client.post(
        f"/webhooks/bale/{tenant.id}",
        json=_start_update(),
        headers={SECRET_HEADER: "hook-secret"},
    )
    assert again.status_code == 200
    user_count = await db_session.scalar(
        select(func.count())
        .select_from(User)
        .where(User.tenant_id == tenant.id, User.bale_user_id == 555001)
    )
    assert user_count == 1


async def test_webhook_accepts_secret_query_parameter(
    api_client, db_session, fernet_key, sent_messages
):
    tenant = await create_tenant(db_session, webhook_secret="hook-secret")

    response = await api_client.post(
        f"/webhooks/bale/{tenant.id}?secret=hook-secret",
        json=_start_update(),
    )

    assert response.status_code == 200


async def test_webhook_rejects_missing_or_wrong_secret(
    api_client, db_session, fernet_key, sent_messages
):
    tenant = await create_tenant(db_session, webhook_secret="hook-secret")
    url = f"/webhooks/bale/{tenant.id}"

    missing = await api_client.post(url, json=_start_update())
    wrong = await api_client.post(
        url, json=_start_update(), headers={SECRET_HEADER: "nope"}
    )
    wrong_query = await api_client.post(f"{url}?secret=nope", json=_start_update())

    assert missing.status_code == 403
    assert wrong.status_code == 403
    assert wrong_query.status_code == 403
    assert sent_messages == []


async def test_webhook_ignores_non_start_updates(
    api_client, db_session, fernet_key, sent_messages
):
    tenant = await create_tenant(db_session)
    update = _start_update()
    update["message"]["text"] = "hello"

    response = await api_client.post(f"/webhooks/bale/{tenant.id}", json=update)

    assert response.status_code == 200
    assert response.json() == {"ok": True}
    assert sent_messages == []
    user_count = await db_session.scalar(
        select(func.count())
        .select_from(User)
        .where(User.tenant_id == tenant.id, User.bale_user_id == 555001)
    )
    assert user_count == 0
