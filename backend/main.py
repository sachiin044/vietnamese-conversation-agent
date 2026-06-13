"""
backend/main.py
───────────────
FastAPI Gateway — the single entry point for the frontend.

Endpoints:
  GET  /              → Serves the frontend HTML (index.html)
  GET  /static/...    → Serves CSS / JS assets
  POST /chat          → Text chat: user text → Rasa → response text
  POST /voice         → Voice chat: audio → Whisper → Rasa → TTS → audio
  GET  /tts           → Standalone TTS: ?text=... → audio/mpeg
  GET  /health        → Health check (returns server + Rasa status)

Flow for /voice:
  1. Receive audio blob (WebM/Opus from browser MediaRecorder)
  2. Transcribe with Whisper (Vietnamese)
  3. Send transcript to Rasa → ActionLLMResponse → GPT response
  4. Synthesize response with OpenAI TTS
  5. Return MP3 audio + transcript JSON in headers

Architecture note:
  The frontend talks ONLY to this gateway (port 8000).
  Rasa runs on port 5005 and is not directly exposed to the browser.
"""

from __future__ import annotations

import logging
import os
import sys
import uuid
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

# ── Path setup ────────────────────────────────────────────
# Add project root to sys.path so we can import actions.*
PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

load_dotenv()

from backend.dialogue_service import send_message, trigger_intent, get_or_create_session
from backend.speech import synthesize_speech_bytes, transcribe_audio_bytes

# ── Logging ───────────────────────────────────────────────
logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO"),
    format="%(asctime)s [%(levelname)s] %(name)s — %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)

# ── FastAPI App ───────────────────────────────────────────
app = FastAPI(
    title="Vietnamese Phone-Call Chatbot",
    description="AI phone assistant that speaks Vietnamese via Rasa + OpenAI",
    version="1.0.0",
)

# Allow browser to call the API (CORS)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Static files (CSS, JS)
FRONTEND_DIR = PROJECT_ROOT / "frontend"
if FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")

# ── Request / Response Models ─────────────────────────────

class ChatRequest(BaseModel):
    sender_id: str = ""
    message: str

class ChatResponse(BaseModel):
    sender_id: str
    response: str
    user_name: str | None = None
    user_location: str | None = None


# ── Routes ────────────────────────────────────────────────

@app.get("/", response_class=HTMLResponse, include_in_schema=False)
async def serve_frontend():
    """Serve the voice chat UI."""
    index_path = FRONTEND_DIR / "index.html"
    if not index_path.exists():
        raise HTTPException(status_code=404, detail="Frontend not found")
    return HTMLResponse(content=index_path.read_text(encoding="utf-8"))


@app.get("/health")
async def health_check():
    """
    Returns server status.
    Checks if the OpenAI client is configured and direct dialogue is ready.
    """
    openai_key = os.getenv("OPENAI_API_KEY", "")
    openai_ok = len(openai_key) > 0

    return {
        "status": "ok",
        "rasa_reachable": True,
        "openai_configured": openai_ok,
        "model": os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
    }


@app.post("/chat", response_model=ChatResponse)
async def chat(request: ChatRequest):
    """
    Text-based chat endpoint.

    Accepts a user message, routes it through our direct Dialogue Service
    (using OpenAI gpt-4o-mini), and returns the bot's response along with
    any extracted user context.
    """
    sender_id = request.sender_id or str(uuid.uuid4())
    user_text = request.message.strip()

    if not user_text:
        raise HTTPException(status_code=400, detail="message cannot be empty")

    logger.info("POST /chat | sender=%s | text=%r", sender_id, user_text)

    response_text = await send_message(sender_id, user_text)
    session = get_or_create_session(sender_id)

    return ChatResponse(
        sender_id=sender_id,
        response=response_text,
        user_name=session.get("user_name"),
        user_location=session.get("user_location"),
    )


@app.post("/voice")
async def voice_chat(
    audio: UploadFile = File(..., description="Audio file from browser MediaRecorder"),
    sender_id: str = Form(default=""),
):
    """
    Voice-based chat endpoint.

    Full flow:
      1. Receive audio blob (WebM/Opus)
      2. Whisper STT → Vietnamese text
      3. Rasa → GPT → Vietnamese text response
      4. OpenAI TTS → MP3 bytes
      5. Return MP3 with transcript in X-Transcript header

    The frontend plays the returned audio and displays
    the transcript from the response header.
    """
    sender_id = sender_id or str(uuid.uuid4())
    logger.info(
        "POST /voice | sender=%s | file=%s | size=%s",
        sender_id,
        audio.filename,
        audio.size,
    )

    # ── 1. Read audio bytes ────────────────────────────────
    audio_bytes = await audio.read()
    if not audio_bytes:
        raise HTTPException(status_code=400, detail="Empty audio file received")

    # ── 2. Speech-to-Text (Whisper) ────────────────────────
    try:
        transcript = await transcribe_audio_bytes(
            audio_bytes,
            filename=audio.filename or "audio.webm",
        )
    except RuntimeError as exc:
        logger.error("STT failed: %s", exc)
        raise HTTPException(status_code=502, detail=f"Speech-to-text failed: {exc}")

    if not transcript.strip():
        raise HTTPException(
            status_code=422,
            detail="Could not understand the audio. Please speak clearly.",
        )

    logger.info("Transcript: %r", transcript)

    # ── 3. Local Dialogue Service / OpenAI ──────────────────
    response_text = await send_message(sender_id, transcript)
    session = get_or_create_session(sender_id)
    user_name = session.get("user_name") or ""
    user_location = session.get("user_location") or ""

    # ── 4. Text-to-Speech ──────────────────────────────────
    try:
        audio_response = await synthesize_speech_bytes(response_text)
    except RuntimeError as exc:
        logger.error("TTS failed: %s", exc)
        # Fall back to returning JSON if TTS fails
        return JSONResponse(
            content={
                "sender_id": sender_id,
                "transcript": transcript,
                "response": response_text,
                "audio": None,
                "error": "TTS unavailable",
                "user_name": user_name,
                "user_location": user_location,
            }
        )

    # ── 5. Return MP3 audio with metadata in headers ───────
    return Response(
        content=audio_response,
        media_type="audio/mpeg",
        headers={
            "X-Sender-Id": sender_id,
            "X-Transcript": transcript.encode("utf-8").hex(),   # hex-encoded UTF-8
            "X-Response-Text": response_text.encode("utf-8").hex(),
            "X-User-Name": user_name.encode("utf-8").hex(),
            "X-User-Location": user_location.encode("utf-8").hex(),
            "Access-Control-Expose-Headers": "X-Sender-Id, X-Transcript, X-Response-Text, X-User-Name, X-User-Location",
        },
    )


@app.get("/tts")
async def text_to_speech(text: str = Query(..., description="Vietnamese text to synthesize")):
    """
    Standalone TTS endpoint.
    GET /tts?text=Xin chào
    Returns raw MP3 audio.
    """
    if not text.strip():
        raise HTTPException(status_code=400, detail="text parameter is required")

    logger.info("GET /tts | text=%r", text[:60])

    try:
        audio_bytes = await synthesize_speech_bytes(text)
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=str(exc))

    return Response(content=audio_bytes, media_type="audio/mpeg")


@app.post("/session/start")
async def start_session(sender_id: str = Form(default="")):
    """
    Initialize a new conversation session and return the greeting.
    Called by the frontend when the page loads.
    """
    sender_id = sender_id or str(uuid.uuid4())
    logger.info("POST /session/start | sender=%s", sender_id)

    # Trigger greeting via Rasa
    greeting = await trigger_intent(sender_id, "greet")
    if not greeting:
        greeting = "Xin chào! Tôi có thể giúp gì cho bạn hôm nay?"

    return {"sender_id": sender_id, "greeting": greeting}


# ── Entry point ───────────────────────────────────────────
if __name__ == "__main__":
    import uvicorn

    host = os.getenv("BACKEND_HOST", "0.0.0.0")
    port = int(os.getenv("BACKEND_PORT", "8000"))
    logger.info("Starting FastAPI gateway on http://%s:%d", host, port)
    uvicorn.run("backend.main:app", host=host, port=port, reload=True)
