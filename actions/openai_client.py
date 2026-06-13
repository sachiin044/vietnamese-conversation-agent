"""
openai_client.py
────────────────
Thin wrapper around the OpenAI Python SDK for:
  - Chat completions (GPT conversation)
  - Text-to-speech (OpenAI TTS)
  - Speech-to-text (Whisper)

All credentials are loaded from environment variables via .env.
Error handling and logging are built-in.
"""

from __future__ import annotations

import logging
import os
from typing import BinaryIO

from dotenv import load_dotenv
from openai import OpenAI, APIError, APITimeoutError, RateLimitError

load_dotenv()

logger = logging.getLogger(__name__)

# ── Configuration ─────────────────────────────────────────
OPENAI_API_KEY: str = os.getenv("OPENAI_API_KEY", "")
OPENAI_MODEL: str = os.getenv("OPENAI_MODEL", "gpt-4.1-mini")
OPENAI_TTS_MODEL: str = os.getenv("OPENAI_TTS_MODEL", "tts-1")
OPENAI_TTS_VOICE: str = os.getenv("OPENAI_TTS_VOICE", "nova")
OPENAI_WHISPER_MODEL: str = os.getenv("OPENAI_WHISPER_MODEL", "whisper-1")

# ── Vietnamese phone-call system prompt ───────────────────
SYSTEM_PROMPT: str = """Bạn là một trợ lý điện thoại thân thiện và hữu ích.

Quy tắc:
- Luôn trả lời bằng tiếng Việt
- Nói tự nhiên như một người đang nói chuyện điện thoại
- Duy trì ngữ cảnh từ các tin nhắn trước
- Nhớ nội dung cuộc trò chuyện trước đó
- Giữ câu trả lời ngắn gọn và rõ ràng
- Thân thiện và lịch sự
- Xử lý các câu hỏi tiếp theo một cách tự nhiên
- Không chuyển ngôn ngữ trừ khi được yêu cầu
- Nếu người dùng cung cấp tên hoặc địa điểm, hãy nhớ và sử dụng thông tin đó

You are a helpful conversational phone assistant.
Rules:
- Always answer ONLY in Vietnamese
- Speak naturally like a human on a phone call
- Maintain context from previous messages
- Remember previous conversation details (names, locations, topics)
- Keep responses concise (2-4 sentences max unless detail is needed)
- Be friendly and warm
- Handle follow-up questions naturally without asking for clarification
- Never switch language unless explicitly asked to"""

if not OPENAI_API_KEY:
    logger.warning(
        "OPENAI_API_KEY is not set. Please configure it in your .env file."
    )

# Singleton OpenAI client
_client: OpenAI | None = None


def _get_client() -> OpenAI:
    """Return (and lazily create) the singleton OpenAI client."""
    global _client
    if _client is None:
        if not OPENAI_API_KEY:
            raise ValueError(
                "OPENAI_API_KEY environment variable is not set. "
                "Copy .env.example to .env and add your key."
            )
        _client = OpenAI(api_key=OPENAI_API_KEY)
    return _client


# ── Chat completion ───────────────────────────────────────

def get_chat_response(
    history: list[dict[str, str]],
    user_message: str,
    user_context: dict | None = None,
) -> str:
    """
    Send the conversation history + current message to OpenAI
    and return the assistant's Vietnamese response.

    Args:
        history:      List of {"role": "...", "content": "..."} dicts
                      (already trimmed to MEMORY_WINDOW by MemoryManager)
        user_message: The latest user utterance (plain text)
        user_context: Optional dict with user_name, user_location, etc.
                      Used to enrich the system prompt.

    Returns:
        The assistant's response text.

    Raises:
        RuntimeError on API failure (after logging).
    """
    client = _get_client()

    # Build enriched system prompt if we have user context
    system_content = SYSTEM_PROMPT
    if user_context:
        context_notes: list[str] = []
        if user_context.get("user_name"):
            context_notes.append(f"Tên người dùng: {user_context['user_name']}")
        if user_context.get("user_location"):
            context_notes.append(f"Địa điểm người dùng: {user_context['user_location']}")
        if context_notes:
            system_content += "\n\n[Thông tin đã biết về người dùng]\n" + "\n".join(context_notes)

    # Assemble messages array: system + history + current message
    messages: list[dict[str, str]] = [{"role": "system", "content": system_content}]
    messages.extend(history)
    messages.append({"role": "user", "content": user_message})

    logger.debug(
        "Sending %d messages to OpenAI (model=%s)", len(messages), OPENAI_MODEL
    )

    try:
        completion = client.chat.completions.create(
            model=OPENAI_MODEL,
            messages=messages,  # type: ignore[arg-type]
            temperature=0.7,
            max_tokens=512,
        )
        response_text: str = completion.choices[0].message.content or ""
        logger.debug("OpenAI response: %s", response_text[:120])
        return response_text.strip()

    except RateLimitError as exc:
        logger.error("OpenAI rate limit exceeded: %s", exc)
        return "Xin lỗi, hệ thống đang bận. Vui lòng thử lại sau ít giây."

    except APITimeoutError as exc:
        logger.error("OpenAI request timed out: %s", exc)
        return "Xin lỗi, kết nối bị chậm. Bạn có thể nói lại không?"

    except APIError as exc:
        logger.error("OpenAI API error: %s", exc)
        return "Đã xảy ra lỗi. Vui lòng thử lại."

    except Exception as exc:  # noqa: BLE001
        logger.exception("Unexpected error calling OpenAI: %s", exc)
        return "Đã xảy ra lỗi không mong muốn. Vui lòng thử lại."


# ── Text-to-Speech ─────────────────────────────────────────

def synthesize_speech(text: str) -> bytes:
    """
    Convert Vietnamese text to audio using OpenAI TTS.

    Args:
        text: Vietnamese text to synthesize.

    Returns:
        Raw MP3 audio bytes.

    Raises:
        RuntimeError on failure.
    """
    client = _get_client()
    logger.debug("Synthesizing TTS for %d chars (voice=%s)", len(text), OPENAI_TTS_VOICE)

    try:
        response = client.audio.speech.create(
            model=OPENAI_TTS_MODEL,
            voice=OPENAI_TTS_VOICE,  # type: ignore[arg-type]
            input=text,
            response_format="mp3",
        )
        audio_bytes: bytes = response.read()
        logger.debug("TTS returned %d bytes", len(audio_bytes))
        return audio_bytes

    except APIError as exc:
        logger.error("OpenAI TTS error: %s", exc)
        raise RuntimeError(f"TTS failed: {exc}") from exc

    except Exception as exc:  # noqa: BLE001
        logger.exception("Unexpected TTS error: %s", exc)
        raise RuntimeError(f"TTS failed: {exc}") from exc


# ── Speech-to-Text ─────────────────────────────────────────

def transcribe_audio(audio_file: BinaryIO, filename: str = "audio.webm") -> str:
    """
    Transcribe Vietnamese audio using OpenAI Whisper.

    Args:
        audio_file: File-like object containing audio data.
        filename:   Filename hint for format detection (e.g. "audio.webm").

    Returns:
        Transcribed Vietnamese text string.

    Raises:
        RuntimeError on failure.
    """
    client = _get_client()
    logger.debug("Transcribing audio file: %s", filename)

    try:
        # Whisper API expects a tuple: (filename, file_bytes, content_type)
        transcript = client.audio.transcriptions.create(
            model=OPENAI_WHISPER_MODEL,
            file=(filename, audio_file, "audio/webm"),
            language="vi",  # Force Vietnamese recognition
            response_format="text",
        )
        text: str = str(transcript).strip()
        logger.debug("Whisper transcript: %s", text[:120])
        return text

    except APIError as exc:
        logger.error("OpenAI Whisper error: %s", exc)
        raise RuntimeError(f"Transcription failed: {exc}") from exc

    except Exception as exc:  # noqa: BLE001
        logger.exception("Unexpected Whisper error: %s", exc)
        raise RuntimeError(f"Transcription failed: {exc}") from exc
