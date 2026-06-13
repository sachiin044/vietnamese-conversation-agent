"""
memory_manager.py
─────────────────
Manages sliding-window conversation history stored in the
Rasa tracker slot `conversation_history`.

Each entry in the history list is an OpenAI-compatible
message dict:
    {"role": "user" | "assistant", "content": "<text>"}

The window is capped at MEMORY_WINDOW (default 20) messages
so the OpenAI context doesn't grow unbounded.
"""

from __future__ import annotations

import logging
import os
import re
from typing import Any

from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger(__name__)

# How many messages (user + assistant combined) to keep
MEMORY_WINDOW: int = int(os.getenv("MEMORY_WINDOW", "20"))


# ── Public API ────────────────────────────────────────────

def get_history(tracker) -> list[dict[str, str]]:
    """
    Retrieve conversation history from the Rasa tracker slot.

    Returns an empty list if the slot is unset or invalid.
    """
    raw = tracker.get_slot("conversation_history")
    if not raw or not isinstance(raw, list):
        return []
    # Validate each entry has expected keys
    validated: list[dict[str, str]] = []
    for entry in raw:
        if isinstance(entry, dict) and "role" in entry and "content" in entry:
            validated.append({"role": entry["role"], "content": entry["content"]})
    return validated


def append_user_message(history: list[dict[str, str]], text: str) -> list[dict[str, str]]:
    """
    Append a user message to history and apply the sliding window.
    Returns the updated (possibly truncated) history.
    """
    history = list(history)  # copy
    history.append({"role": "user", "content": text})
    return _apply_window(history)


def append_assistant_message(
    history: list[dict[str, str]], text: str
) -> list[dict[str, str]]:
    """
    Append an assistant message to history and apply the sliding window.
    Returns the updated (possibly truncated) history.
    """
    history = list(history)  # copy
    history.append({"role": "assistant", "content": text})
    return _apply_window(history)


def extract_user_name(history: list[dict[str, str]]) -> str | None:
    """
    Scan history for the most recent mention of user's name.
    Looks for patterns like 'tên tôi là X' or 'tôi tên là X'.
    Returns the name string or None.
    """
    patterns = [
        r"tên\s+tôi\s+là\s+([A-ZÀ-Ỵa-zà-ỵ]+)",
        r"tôi\s+tên\s+là\s+([A-ZÀ-Ỵa-zà-ỵ]+)",
        r"gọi\s+tôi\s+là\s+([A-ZÀ-Ỵa-zà-ỵ]+)",
        r"my\s+name\s+is\s+([A-Za-z]+)",
    ]
    # Search from most recent to oldest
    for entry in reversed(history):
        if entry["role"] != "user":
            continue
        for pattern in patterns:
            match = re.search(pattern, entry["content"], re.IGNORECASE)
            if match:
                return match.group(1).strip()
    return None


def extract_user_location(history: list[dict[str, str]]) -> str | None:
    """
    Scan history for the most recent mention of user's location.
    """
    patterns = [
        r"tôi\s+(?:sống|ở|đang ở|đang sống)\s+(?:ở\s+)?([A-ZÀ-Ỵa-zà-ỵ\s]+?)(?:\.|,|$)",
        r"nhà\s+tôi\s+ở\s+([A-ZÀ-Ỵa-zà-ỵ\s]+?)(?:\.|,|$)",
        r"tôi\s+là\s+người\s+([A-ZÀ-Ỵa-zà-ỵ\s]+?)(?:\.|,|$)",
        r"i\s+live\s+in\s+([A-Za-z\s]+?)(?:\.|,|$)",
    ]
    for entry in reversed(history):
        if entry["role"] != "user":
            continue
        for pattern in patterns:
            match = re.search(pattern, entry["content"], re.IGNORECASE)
            if match:
                return match.group(1).strip()
    return None


def build_context_summary(tracker) -> dict[str, Any]:
    """
    Build a summary of known user facts from tracker slots.
    Used to inject extra context into the system prompt.
    """
    name = tracker.get_slot("user_name")
    location = tracker.get_slot("user_location")
    history = get_history(tracker)

    # Try to infer from history if slots are empty
    if not name:
        name = extract_user_name(history)
    if not location:
        location = extract_user_location(history)

    return {
        "user_name": name,
        "user_location": location,
        "history_length": len(history),
    }


# ── Private helpers ───────────────────────────────────────

def _apply_window(history: list[dict[str, str]]) -> list[dict[str, str]]:
    """
    Trim history to the last MEMORY_WINDOW messages.
    Always keeps an even count (user+assistant pairs) if possible.
    """
    if len(history) > MEMORY_WINDOW:
        history = history[-MEMORY_WINDOW:]
    return history
