"""Minimal async client for the Bale Bot API.

Bale mirrors the Telegram Bot API shape: every call is a POST to
``{base_url}/bot{token}/{method}`` returning ``{"ok": true, ...}``. Tokens are
per tenant and are decrypted only at call time; they never appear in logs.
"""

from __future__ import annotations

from typing import Any

import httpx

from app.core.config import settings


class BaleAPIError(RuntimeError):
    """Raised when Bale rejects a call or answers with a non-2xx status."""

    def __init__(self, method: str, status_code: int, description: str) -> None:
        self.method = method
        self.status_code = status_code
        self.description = description
        super().__init__(f"Bale API {method} failed ({status_code}): {description}")


class BaleClient:
    """Thin async wrapper around the Bale Bot API."""

    def __init__(
        self,
        token: str,
        *,
        base_url: str | None = None,
        timeout: float = 10.0,
    ) -> None:
        if not token:
            raise ValueError("BaleClient requires a bot token")
        self._token = token
        self._base_url = (base_url or settings.bale_api_base_url).rstrip("/")
        self._timeout = timeout

    def _url(self, method: str) -> str:
        return f"{self._base_url}/bot{self._token}/{method}"

    async def _call(self, method: str, payload: dict[str, Any] | None = None) -> dict:
        async with httpx.AsyncClient(timeout=self._timeout) as client:
            response = await client.post(self._url(method), json=payload or {})

        try:
            body = response.json()
        except ValueError as exc:
            raise BaleAPIError(
                method, response.status_code, "response is not JSON"
            ) from exc

        if not isinstance(body, dict):
            raise BaleAPIError(method, response.status_code, "unexpected response body")
        if response.status_code >= 400 or body.get("ok") is False:
            description = str(body.get("description") or response.reason_phrase)
            raise BaleAPIError(method, response.status_code, description)

        return body

    async def get_me(self) -> dict:
        """Return the bot's own profile (``getMe``)."""
        return await self._call("getMe")

    async def set_webhook(self, url: str) -> dict:
        """Register ``url`` as the bot's webhook (``setWebhook``)."""
        return await self._call("setWebhook", {"url": url})

    async def delete_webhook(self) -> dict:
        """Remove the bot's webhook (``deleteWebhook``)."""
        return await self._call("deleteWebhook")

    async def send_message(
        self,
        chat_id: int,
        text: str,
        reply_markup: dict | None = None,
    ) -> dict:
        """Send a text message, optionally with an inline keyboard (``sendMessage``)."""
        payload: dict[str, Any] = {"chat_id": chat_id, "text": text}
        if reply_markup is not None:
            payload["reply_markup"] = reply_markup
        return await self._call("sendMessage", payload)
