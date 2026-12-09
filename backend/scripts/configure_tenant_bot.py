"""Configure a tenant's Bale bot credentials.

Usage (from the ``backend/`` directory, with Postgres running and migrated):

    python scripts/configure_tenant_bot.py --tenant-slug default \
        --bot-token "123456:AA..." --bot-username konkoor_bot \
        --webhook-secret "$(openssl rand -hex 24)"

The bot token is encrypted with ``TOKEN_ENCRYPTION_KEY`` before it is stored.
Pass ``--webhook-secret ""`` to clear the secret and accept unsigned webhooks
(local development only). Fields that are omitted are left unchanged.
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import select  # noqa: E402

from app.core.config import settings  # noqa: E402
from app.core.database import AsyncSessionLocal, engine  # noqa: E402
from app.core.security import SecurityConfigError, encrypt_bot_token  # noqa: E402
from app.models import Tenant  # noqa: E402


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Set a tenant's encrypted Bale bot token, username and webhook secret."
    )
    parser.add_argument("--tenant-slug", required=True, help="tenant slug, e.g. 'default'")
    parser.add_argument("--bot-token", help="Bale bot token (stored encrypted)")
    parser.add_argument("--bot-username", help="Bale bot username without '@'")
    parser.add_argument(
        "--webhook-secret",
        help="value for X-Bale-Bot-Api-Secret-Token; empty string clears it",
    )
    return parser.parse_args()


async def configure(args: argparse.Namespace) -> int:
    if args.bot_token is None and args.bot_username is None and args.webhook_secret is None:
        print("nothing to do: pass --bot-token, --bot-username and/or --webhook-secret")
        return 2

    if args.bot_token is not None and not args.bot_token.strip():
        print("--bot-token must not be empty")
        return 2

    async with AsyncSessionLocal() as session:
        tenant = await session.scalar(
            select(Tenant).where(Tenant.slug == args.tenant_slug)
        )
        if tenant is None:
            print(f"tenant '{args.tenant_slug}' not found")
            return 1

        changed: list[str] = []
        if args.bot_token is not None:
            tenant.bale_bot_token_encrypted = encrypt_bot_token(args.bot_token.strip())
            changed.append("bale_bot_token_encrypted")
        if args.bot_username is not None:
            tenant.bale_bot_username = args.bot_username.strip().lstrip("@") or None
            changed.append("bale_bot_username")
        if args.webhook_secret is not None:
            tenant.bale_webhook_secret = args.webhook_secret.strip() or None
            changed.append("bale_webhook_secret")

        await session.commit()
        print(f"updated tenant '{tenant.slug}' (id={tenant.id}): {', '.join(changed)}")

    return 0


async def main() -> int:
    args = parse_args()
    try:
        return await configure(args)
    except SecurityConfigError as exc:
        print(f"security configuration error: {exc}")
        return 2
    finally:
        await engine.dispose()


if __name__ == "__main__":
    if not settings.token_encryption_key:
        print("TOKEN_ENCRYPTION_KEY is not set; cannot encrypt bot tokens")
        sys.exit(2)
    sys.exit(asyncio.run(main()))
