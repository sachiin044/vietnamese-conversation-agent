# Vietnamese Phone-Call Conversation Agent 🎙️

A production-ready phone-call style AI assistant that speaks Vietnamese.
Built with **Rasa 3.6**, **OpenAI GPT-4.1-mini**, **Whisper STT**, **OpenAI TTS**, and a **FastAPI** gateway with a dark glassmorphism voice UI.

---

## Architecture

```
Browser (Voice UI)
    ↕ REST
FastAPI Gateway (port 8000)
    ↕ HTTP           ↕ OpenAI API
Rasa Core (port 5005)
    ↕ Rasa SDK
Rasa Action Server (port 5055)
    ↓
OpenAI GPT-4.1-mini → Vietnamese response
```

## Features

- 🎙️ **Voice input** via browser microphone (WebM/Opus)
- 🔊 **Voice output** via OpenAI TTS (Vietnamese nova voice)
- 🧠 **Conversational memory** — sliding window of 20 messages
- 📞 **Phone-call UI** — dark glassmorphism design, call timer
- 🇻🇳 **Vietnamese-first** — Whisper STT forced to `vi`, GPT always responds in Vietnamese
- 💬 **Text fallback** — type messages when mic isn't available
- 🔄 **Context memory** — remembers name, location, topics across the session

---

## Quick Start (Windows)

### Step 1 — Prerequisites

Make sure you have **Python 3.10** installed:
```powershell
python --version
# Should print: Python 3.10.x
```

If not, download from: https://www.python.org/downloads/release/python-31011/

### Step 2 — Create Virtual Environment

Open PowerShell in the project folder:

```powershell
# Navigate to the project
cd "c:\Users\sachi\OneDrive\Desktop\New folder\vietnamese-phone-chatbot"

# Create venv with Python 3.10
python -m venv venv --python=python3.10

# Activate venv
venv\Scripts\activate

# Confirm Python version inside venv
python --version
```

### Step 3 — Install Dependencies

```powershell
# With venv active:
pip install --upgrade pip
pip install -r requirements.txt
```

> ⚠️ Rasa installation takes 5–10 minutes. This is normal.

### Step 4 — Configure API Key

```powershell
# Copy the example env file
copy .env.example .env

# Edit .env and add your OpenAI key
notepad .env
```

Your `.env` should look like:
```
OPENAI_API_KEY=sk-proj-...your-key-here...
OPENAI_MODEL=gpt-4.1-mini
OPENAI_TTS_MODEL=tts-1
OPENAI_TTS_VOICE=nova
OPENAI_WHISPER_MODEL=whisper-1
MEMORY_WINDOW=20
RASA_URL=http://localhost:5005
BACKEND_PORT=8000
LOG_LEVEL=INFO
```

### Step 5 — Train the Rasa Model

```powershell
# With venv active, from the project root:
venv\Scripts\activate
cd rasa
rasa train
cd ..
```

Training takes 2–5 minutes. The model is saved to `rasa/models/`.

### Step 6 — Start All Services

**Option A: Use the startup script (easiest)**
```
Double-click start.bat
```

**Option B: Manual (3 separate terminals)**

Terminal 1 — Action Server:
```powershell
venv\Scripts\activate
cd rasa
rasa run actions --port 5055
```

Terminal 2 — Rasa Core:
```powershell
venv\Scripts\activate
cd rasa
rasa run --enable-api --cors "*" --port 5005 --endpoints endpoints.yml
```

Terminal 3 — FastAPI Gateway:
```powershell
venv\Scripts\activate
python -m uvicorn backend.main:app --host 0.0.0.0 --port 8000 --reload
```

### Step 7 — Open the Chatbot

Go to: **http://localhost:8000**

The bot will automatically greet you in Vietnamese!

---

## Usage

### Voice Mode
1. Click and **hold the mic button** (purple circle at the bottom)
2. Speak in Vietnamese
3. Release the button
4. Wait for the bot's voice response

### Text Mode
1. Type in Vietnamese in the text input at the bottom
2. Press **Enter** or click the send button

### Controls
- 🔊 **Speaker icon** — toggle TTS playback on/off
- ✕ **X button** — clear conversation and start fresh

---

## Memory System

The bot remembers:
- **Your name** — if you say "Tên tôi là Minh", it remembers throughout the session
- **Your location** — if you say "Tôi sống ở Hà Nội"
- **All conversation context** — last 20 messages sent to GPT every time

Example session:
```
Bot:  "Xin chào! Tôi có thể giúp gì cho bạn?"
User: "Tên tôi là Minh"
Bot:  "Xin chào Minh! Rất vui được gặp bạn."
...
User: "Tên tôi là gì?"
Bot:  "Tên của bạn là Minh."
```

---

## Project Structure

```
vietnamese-phone-chatbot/
├── rasa/                    # Rasa NLU + dialogue
│   ├── config.yml           # Pipeline + policies
│   ├── domain.yml           # Intents, slots, actions
│   ├── endpoints.yml        # Action server URL
│   └── data/
│       ├── nlu.yml          # Vietnamese training examples
│       ├── stories.yml      # Conversation stories
│       └── rules.yml        # Deterministic rules
│
├── actions/                 # Custom action server
│   ├── actions.py           # ActionLLMResponse + ActionGreet
│   ├── memory_manager.py    # Sliding window history
│   └── openai_client.py     # OpenAI API wrapper
│
├── backend/                 # FastAPI gateway
│   ├── main.py              # Routes: /chat, /voice, /tts
│   ├── speech.py            # Whisper STT + OpenAI TTS
│   └── rasa_client.py       # HTTP client for Rasa
│
├── frontend/                # Browser UI
│   ├── index.html           # Phone-call UI
│   ├── style.css            # Dark glassmorphism design
│   └── app.js               # MediaRecorder + API calls
│
├── .env.example             # Environment variable template
├── .env                     # Your secrets (never commit!)
├── requirements.txt         # Python dependencies
├── start.bat                # Windows one-click startup
└── README.md                # This file
```

---

## Troubleshooting

### "Cannot connect to Rasa"
- Make sure all 3 services are running
- Check Rasa started correctly: `curl http://localhost:5005/version`

### "OPENAI_API_KEY is not set"
- Edit your `.env` file and add the key
- Make sure there are no spaces: `OPENAI_API_KEY=sk-...`

### "rasa: command not found"
- Make sure venv is activated: `venv\Scripts\activate`

### Microphone not working
- Allow microphone access in browser when prompted
- Use Chrome or Firefox (best MediaRecorder support)
- HTTPS is required for mic on non-localhost deployments

### Rasa training fails
- Confirm Python 3.10: `python --version`
- Try: `pip install rasa==3.6.20 --no-cache-dir`

### Vietnamese characters display incorrectly
- Ensure your terminal is using UTF-8: `chcp 65001`

---

## API Reference

| Endpoint | Method | Description |
|---|---|---|
| `/` | GET | Serves the voice chat UI |
| `/health` | GET | Health check (Rasa status) |
| `/session/start` | POST | Start session, get greeting |
| `/chat` | POST | Send text message |
| `/voice` | POST | Send audio, get MP3 response |
| `/tts?text=...` | GET | Text-to-speech |

---

## Environment Variables

| Variable | Default | Description |
|---|---|---|
| `OPENAI_API_KEY` | *(required)* | Your OpenAI API key |
| `OPENAI_MODEL` | `gpt-4.1-mini` | Chat completion model |
| `OPENAI_TTS_MODEL` | `tts-1` | TTS model |
| `OPENAI_TTS_VOICE` | `nova` | TTS voice |
| `OPENAI_WHISPER_MODEL` | `whisper-1` | STT model |
| `MEMORY_WINDOW` | `20` | Messages kept in context |
| `RASA_URL` | `http://localhost:5005` | Rasa server URL |
| `BACKEND_PORT` | `8000` | FastAPI gateway port |
| `LOG_LEVEL` | `INFO` | Logging verbosity |
