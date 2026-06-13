"""
backend/dialogue_service.py
───────────────────────────
A direct LLM dialogue and session memory manager.
Bypasses the Rasa service entirely, providing:
  - In-memory thread-safe user session store.
  - Conversational memory sliding-window (capping at MEMORY_WINDOW).
  - Dynamic extraction of user attributes (name, location) in Vietnamese.
  - Direct integration with OpenAI via actions.openai_client.
"""

from __future__ import annotations

import logging
import os
import re
from typing import Any
from dotenv import load_dotenv

from actions.openai_client import get_chat_response

load_dotenv()

logger = logging.getLogger(__name__)

# Config
MEMORY_WINDOW: int = int(os.getenv("MEMORY_WINDOW", "20"))
GREETING_MESSAGE: str = "Xin chào! Tôi có thể giúp gì cho bạn hôm nay?"

# In-memory session store: sender_id -> session_dict
_SESSIONS: dict[str, dict[str, Any]] = {}


def get_or_create_session(sender_id: str) -> dict[str, Any]:
    """Retrieve or initialize a conversation session."""
    if sender_id not in _SESSIONS:
        logger.info("Initializing new direct session for sender=%s", sender_id)
        _SESSIONS[sender_id] = {
            "history": [],  # list of {"role": "user"|"assistant", "content": "str"}
            "user_name": None,
            "user_location": None,
        }
    return _SESSIONS[sender_id]


def extract_user_name(text: str) -> str | None:
    """
    Scan text for a Vietnamese name.
    Matches phrases like: "tên tôi là Minh", "tôi tên là Minh", "gọi tôi là Minh".
    """
    patterns = [
        r"tên\s+tôi\s+là\s+([A-ZÀ-Ỵa-zà-ỵ]+)",
        r"tôi\s+tên\s+là\s+([A-ZÀ-Ỵa-zà-ỵ]+)",
        r"gọi\s+tôi\s+là\s+([A-ZÀ-Ỵa-zà-ỵ]+)",
        r"my\s+name\s+is\s+([A-Za-z]+)",
    ]
    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            return match.group(1).strip()
    return None


def extract_user_location(text: str) -> str | None:
    """
    Scan text for a Vietnamese location.
    Matches phrases like: "tôi sống ở Hà Nội", "tôi ở Đà Nẵng", "nhà tôi ở Sài Gòn".
    """
    patterns = [
        r"tôi\s+(?:sống|ở|đang ở|đang sống)\s+(?:ở\s+)?([A-ZÀ-Ỵa-zà-ỵ\s]+?)(?:\.|,|$)",
        r"nhà\s+tôi\s+ở\s+([A-ZÀ-Ỵa-zà-ỵ\s]+?)(?:\.|,|$)",
        r"tôi\s+là\s+người\s+([A-ZÀ-Ỵa-zà-ỵ\s]+?)(?:\.|,|$)",
        r"i\s+live\s+in\s+([A-Za-z\s]+?)(?:\.|,|$)",
    ]
    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            return match.group(1).strip()
    return None


async def trigger_intent(sender_id: str, intent_name: str) -> str:
    """
    Trigger a specific conversational flow.
    For 'greet', initializes and seeds the conversation with the greeting message.
    """
    session = get_or_create_session(sender_id)
    if intent_name == "greet":
        # Clear or seed session history with greeting if empty
        if not session["history"]:
            session["history"].append({"role": "assistant", "content": GREETING_MESSAGE})
        return GREETING_MESSAGE
    return ""


async def send_message(sender_id: str, text: str) -> str:
    """
    Processes a user message, updates context memory, calls OpenAI,
    updates sliding window history, and returns the response.
    """
    session = get_or_create_session(sender_id)
    user_text = text.strip()

    if not user_text:
        return "Xin lỗi, tôi không nghe rõ. Bạn có thể nói lại không?"

    logger.info("DirectDialogue | sender=%s | text=%r", sender_id, user_text)

    # 1. Update dynamic memory values if found in user text
    extracted_name = extract_user_name(user_text)
    if extracted_name:
        session["user_name"] = extracted_name
        logger.info("Extracted name: %s", extracted_name)

    extracted_loc = extract_user_location(user_text)
    if extracted_loc:
        session["user_location"] = extracted_loc
        logger.info("Extracted location: %s", extracted_loc)

    # 2. Build enriched context notes
    context_dict = {
        "user_name": session["user_name"],
        "user_location": session["user_location"],
    }

    # 3. Call OpenAI get_chat_response (which appends current user message)
    # We pass the history prior to the current user message
    try:
        response_text = get_chat_response(
            history=session["history"],
            user_message=user_text,
            user_context=context_dict,
        )
    except Exception as exc:
        logger.exception("DialogueService failed to get OpenAI response: %s", exc)
        return "Đã xảy ra lỗi khi kết nối với trí tuệ nhân tạo. Vui lòng thử lại."

    # 4. Save user & assistant messages to history
    session["history"].append({"role": "user", "content": user_text})
    session["history"].append({"role": "assistant", "content": response_text})

    # Apply sliding window
    if len(session["history"]) > MEMORY_WINDOW:
        session["history"] = session["history"][-MEMORY_WINDOW:]

    return response_text


def clear_session(sender_id: str) -> None:
    """Clear memory for a given sender ID."""
    if sender_id in _SESSIONS:
        del _SESSIONS[sender_id]
        logger.info("Cleared session memory for sender=%s", sender_id)
