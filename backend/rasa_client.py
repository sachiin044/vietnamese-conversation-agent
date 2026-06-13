"""
backend/rasa_client.py
──────────────────────
Async HTTP client for communicating with the Rasa REST webhook.

Rasa REST API endpoint:
  POST /webhooks/rest/webhook
  Body: {"sender": "<sender_id>", "message": "<text>"}
  Response: [{"recipient_id": "...", "text": "..."}, ...]

This module abstracts the Rasa HTTP calls so the FastAPI
gateway doesn't couple directly to Rasa's API shape.
"""

from __future__ import annotations

import logging
import os

import httpx
from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger(__name__)

RASA_URL: str = os.getenv("RASA_URL", "http://localhost:5005")
RASA_WEBHOOK: str = f"{RASA_URL}/webhooks/rest/webhook"

# Timeout in seconds for Rasa requests
REQUEST_TIMEOUT: float = 30.0


async def send_message(sender_id: str, text: str) -> str:
    """
    Send a text message to Rasa and return the bot's response.

    Args:
        sender_id: Unique identifier for this conversation/user.
                   Rasa uses this to maintain per-user tracker state.
        text:      The user's message.

    Returns:
        The bot's response text (concatenated if multiple messages).
        Returns an error message string on failure.
    """
    payload = {"sender": sender_id, "message": text}
    logger.debug("→ Rasa [%s] %r", sender_id, text)

    try:
        async with httpx.AsyncClient(timeout=REQUEST_TIMEOUT) as client:
            resp = await client.post(RASA_WEBHOOK, json=payload)
            resp.raise_for_status()
            messages: list[dict] = resp.json()

        if not messages:
            logger.warning("Rasa returned empty response for sender=%s", sender_id)
            return "Xin lỗi, tôi không hiểu. Bạn có thể nói lại không?"

        # Concatenate all text parts (Rasa may return multiple messages)
        parts = [msg.get("text", "") for msg in messages if msg.get("text")]
        response_text = " ".join(parts).strip()
        logger.debug("← Rasa response: %r", response_text[:120])
        return response_text or "Xin lỗi, có lỗi xảy ra."

    except httpx.ConnectError:
        logger.error("Cannot connect to Rasa at %s — is the server running?", RASA_URL)
        return "Máy chủ Rasa chưa sẵn sàng. Vui lòng thử lại sau."

    except httpx.TimeoutException:
        logger.error("Rasa request timed out after %.1fs", REQUEST_TIMEOUT)
        return "Yêu cầu mất quá nhiều thời gian. Vui lòng thử lại."

    except httpx.HTTPStatusError as exc:
        logger.error("Rasa HTTP error %d: %s", exc.response.status_code, exc)
        return "Đã xảy ra lỗi khi kết nối với máy chủ."

    except Exception as exc:  # noqa: BLE001
        logger.exception("Unexpected error calling Rasa: %s", exc)
        return "Đã xảy ra lỗi không mong muốn."


async def trigger_intent(sender_id: str, intent_name: str) -> str:
    """
    Trigger a specific Rasa intent programmatically.
    Used to fire the session start / greeting without a user message.

    Args:
        sender_id:   Conversation ID.
        intent_name: Rasa intent name (e.g. "greet").

    Returns:
        Bot response text.
    """
    url = f"{RASA_URL}/conversations/{sender_id}/trigger_intent"
    payload = {
        "name": intent_name,
        "entities": [],
    }
    logger.debug("Triggering intent=%r for sender=%s", intent_name, sender_id)

    try:
        async with httpx.AsyncClient(timeout=REQUEST_TIMEOUT) as client:
            resp = await client.post(url, json=payload)
            resp.raise_for_status()
            data = resp.json()

        messages = data.get("messages", [])
        parts = [msg.get("text", "") for msg in messages if msg.get("text")]
        return " ".join(parts).strip()

    except Exception as exc:  # noqa: BLE001
        logger.warning("trigger_intent failed (%s) — falling back to send_message", exc)
        # Fallback: send a greeting text instead
        return await send_message(sender_id, "xin chào")
