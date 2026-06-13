"""
actions.py
──────────
Custom Rasa actions for the Vietnamese Phone-Call Chatbot.

Actions defined here:
  1. ActionSessionStart   – overrides default session start to auto-greet
  2. ActionGreet          – sends the opening Vietnamese greeting
  3. ActionLLMResponse    – the core LLM conversation handler:
       • Retrieves sliding-window history from tracker slot
       • Builds OpenAI message array (system + history + user)
       • Calls GPT via openai_client
       • Saves updated history back to tracker slot
       • Returns Vietnamese response to the user

All actions log extensively for debugging.
"""

from __future__ import annotations

import logging
import os

from dotenv import load_dotenv
from rasa_sdk import Action, Tracker
from rasa_sdk.executor import CollectingDispatcher
from rasa_sdk.events import SessionStarted, ActionExecuted, SlotSet

from actions.memory_manager import (
    get_history,
    append_user_message,
    append_assistant_message,
    build_context_summary,
)
from actions.openai_client import get_chat_response

load_dotenv()

# ── Logging setup ─────────────────────────────────────────
logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO"),
    format="%(asctime)s [%(levelname)s] %(name)s — %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)

# Opening greeting text (sent automatically on session start)
GREETING_MESSAGE: str = "Xin chào! Tôi có thể giúp gì cho bạn hôm nay?"


# ─────────────────────────────────────────────────────────
# 1. ActionSessionStart
#    Overrides Rasa's default session start to immediately
#    greet the user without requiring a trigger message.
# ─────────────────────────────────────────────────────────
class ActionSessionStart(Action):
    """
    Override the default session start so the bot speaks first,
    exactly like picking up a phone call.
    """

    def name(self) -> str:
        return "action_session_start"

    async def run(
        self,
        dispatcher: CollectingDispatcher,
        tracker: Tracker,
        domain: dict,
    ) -> list:
        logger.info("Session started — sending auto-greeting")

        # Rasa requires these two events to properly initialize a session
        events = [SessionStarted(), ActionExecuted("action_listen")]

        # Send the greeting
        dispatcher.utter_message(text=GREETING_MESSAGE)

        # Seed the conversation history with the bot's opening line
        initial_history = append_assistant_message([], GREETING_MESSAGE)
        events.append(SlotSet("conversation_history", initial_history))

        return events


# ─────────────────────────────────────────────────────────
# 2. ActionGreet
#    Called when the user explicitly greets (intent: greet).
#    Responds naturally without resetting history.
# ─────────────────────────────────────────────────────────
class ActionGreet(Action):
    """
    Responds to an explicit user greeting.
    Uses LLM so the response feels natural, not canned.
    """

    def name(self) -> str:
        return "action_greet"

    async def run(
        self,
        dispatcher: CollectingDispatcher,
        tracker: Tracker,
        domain: dict,
    ) -> list:
        user_text: str = tracker.latest_message.get("text", "xin chào")
        logger.info("ActionGreet triggered | user_text=%r", user_text)

        history = get_history(tracker)
        context = build_context_summary(tracker)

        # For a greeting, use a short warm response via LLM
        history = append_user_message(history, user_text)
        response = get_chat_response(history, user_text, user_context=context)

        # If LLM returned empty for some reason, use default
        if not response:
            response = GREETING_MESSAGE

        history = append_assistant_message(history, response)
        dispatcher.utter_message(text=response)

        return [SlotSet("conversation_history", history)]


# ─────────────────────────────────────────────────────────
# 3. ActionLLMResponse
#    The core action — routes every substantive message
#    through GPT-4.1-mini with full conversation history.
# ─────────────────────────────────────────────────────────
class ActionLLMResponse(Action):
    """
    Main conversational action. Handles ALL user messages
    that don't match a simpler rule (goodbye, etc.).

    Flow:
      1. Get user's latest message
      2. Load sliding-window history from tracker slot
      3. Build context (known user name/location)
      4. Append user message to history
      5. Call OpenAI GPT with full history
      6. Append assistant response to history
      7. Save updated history back to tracker slot
      8. Dispatch response to the user
    """

    def name(self) -> str:
        return "action_llm_response"

    async def run(
        self,
        dispatcher: CollectingDispatcher,
        tracker: Tracker,
        domain: dict,
    ) -> list:
        # ── Step 1: Extract user message ──────────────────
        user_text: str = tracker.latest_message.get("text", "").strip()

        if not user_text:
            logger.warning("ActionLLMResponse received empty user text — skipping")
            dispatcher.utter_message(text="Xin lỗi, bạn có thể nói lại không?")
            return []

        logger.info("ActionLLMResponse | user_text=%r", user_text)

        # ── Step 2: Load history ───────────────────────────
        history = get_history(tracker)
        logger.debug("History length before update: %d", len(history))

        # ── Step 3: Build user context ─────────────────────
        context = build_context_summary(tracker)
        logger.debug("User context: %s", context)

        # ── Step 4: Append user message ────────────────────
        history = append_user_message(history, user_text)

        # ── Step 5: Call OpenAI ────────────────────────────
        # NOTE: We pass history WITHOUT the current message since
        # get_chat_response appends it separately as "user_message"
        # So we pass history[:-1] (all but the last we just added)
        response = get_chat_response(
            history=history[:-1],   # previous context only
            user_message=user_text,
            user_context=context,
        )
        logger.info("LLM response: %r", response[:100])

        # ── Step 6: Append assistant response ──────────────
        history = append_assistant_message(history, response)

        # ── Step 7: Update tracker slot ───────────────────
        events = [SlotSet("conversation_history", history)]

        # Also update name/location slots if found in conversation
        if context.get("user_name") and not tracker.get_slot("user_name"):
            events.append(SlotSet("user_name", context["user_name"]))
        if context.get("user_location") and not tracker.get_slot("user_location"):
            events.append(SlotSet("user_location", context["user_location"]))

        # ── Step 8: Send response ──────────────────────────
        dispatcher.utter_message(text=response)

        return events
