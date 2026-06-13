"""
backend/speech.py
─────────────────
Speech processing utilities for the FastAPI gateway:
  - transcribe_audio_bytes() → Whisper STT → Vietnamese text
  - synthesize_speech_bytes() → OpenAI TTS → MP3 bytes

These are thin async wrappers around the openai_client
functions, adapted to work with raw bytes (for HTTP multipart).
"""

from __future__ import annotations

import io
import logging
import os
import sys

from dotenv import load_dotenv

# Add project root to path so we can import from actions/
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from actions.openai_client import synthesize_speech, transcribe_audio

load_dotenv()

logger = logging.getLogger(__name__)


async def transcribe_audio_bytes(audio_bytes: bytes, filename: str = "audio.webm") -> str:
    """
    Convert raw audio bytes (from HTTP upload) to Vietnamese text
    using OpenAI Whisper.

    Args:
        audio_bytes: Raw audio data (WebM, MP4, WAV, etc.)
        filename:    Filename hint — Whisper uses it for format detection.

    Returns:
        Transcribed Vietnamese text.

    Raises:
        RuntimeError if transcription fails.
    """
    logger.debug("Transcribing %d bytes of audio (%s)", len(audio_bytes), filename)

    # Wrap bytes in a file-like object for the OpenAI SDK
    audio_file = io.BytesIO(audio_bytes)
    audio_file.name = filename  # Some SDK versions check .name attribute

    try:
        text = transcribe_audio(audio_file, filename=filename)
        logger.info("Transcription result: %r", text[:100] if text else "(empty)")
        return text
    except RuntimeError as exc:
        logger.error("Transcription failed: %s", exc)
        raise


async def synthesize_speech_bytes(text: str) -> bytes:
    """
    Convert Vietnamese text to MP3 audio bytes using OpenAI TTS.

    Args:
        text: Vietnamese text to speak.

    Returns:
        Raw MP3 audio bytes for streaming to the browser.

    Raises:
        RuntimeError if synthesis fails.
    """
    logger.debug("Synthesizing speech for %d chars", len(text))

    try:
        audio_bytes = synthesize_speech(text)
        logger.info("TTS generated %d bytes", len(audio_bytes))
        return audio_bytes
    except RuntimeError as exc:
        logger.error("TTS synthesis failed: %s", exc)
        raise
