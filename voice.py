"""
voice.py - the server side of voice interviews.

  - Listening: your recorded answer is sent to Whisper on Groq (uses the same free GROQ_API_KEY). If there is no
    Groq key, the browser's own speech recognition is used instead.
  - Speaking: natural neural voices through the free `edge-tts` package (no key). If it is not installed or cannot
    be reached, the browser's built-in voice is used instead.

Your key is read from the environment by name and never leaves this server.
"""
import asyncio
import importlib.util
import io
import os
import threading

import requests

import demo

WHISPER_URL = "https://api.groq.com/openai/v1/audio/transcriptions"
WHISPER_MODEL = os.environ.get("WHISPER_MODEL", "whisper-large-v3-turbo")
MAX_AUDIO_BYTES = 12 * 1024 * 1024
MAX_SPEAK_CHARS = 900
HINT = "A product manager interview answer: user research, metrics, retention, prioritisation, trade-offs, MVP, KPI."

VOICES = [
    ("en-IN-NeerjaNeural", "Neerja (India, female)"), ("en-IN-PrabhatNeural", "Prabhat (India, male)"),
    ("en-US-AriaNeural", "Aria (US, female)"), ("en-US-GuyNeural", "Guy (US, male)"),
    ("en-GB-SoniaNeural", "Sonia (UK, female)"), ("en-GB-RyanNeural", "Ryan (UK, male)"),
    ("hi-IN-SwaraNeural", "Swara (Hindi, female)"), ("hi-IN-MadhurNeural", "Madhur (Hindi, male)"),
]
VOICE_IDS = {v for v, _ in VOICES}
DEFAULT_BY_LANG = {"en-IN": "en-IN-NeerjaNeural", "en-US": "en-US-AriaNeural", "en-GB": "en-GB-SoniaNeural", "hi-IN": "hi-IN-SwaraNeural"}
# Whisper sometimes "hears" these when there is only silence or noise
PHANTOMS = {"thank you", "thanks for watching", "thank you for watching", "you", "bye", "okay", "ok"}


def _edge_available():
    try:
        import edge_tts  # noqa: F401
        return True
    except ImportError:
        return False


def _local_available():
    return importlib.util.find_spec("faster_whisper") is not None


def stt_kind():
    """whisper = Groq's Whisper (free key), local = Whisper running on this computer (free, no key), browser = Chrome/Edge."""
    choice = os.environ.get("COACH_STT", "")
    if choice == "browser":
        return "browser"
    if choice != "local" and os.environ.get("GROQ_API_KEY", "").strip():
        return "whisper"
    return "local" if _local_available() else "browser"


def caps():
    """What this install can do. The page uses it to choose between the good and the fallback path."""
    if demo.ENABLED:                      # the public demo uses the visitor's own browser for voice, so it costs nothing
        return {"stt": "browser", "tts": "browser", "voices": []}
    stt = stt_kind()
    tts = "edge" if _edge_available() and os.environ.get("COACH_TTS") != "browser" else "browser"
    return {"stt": stt, "tts": tts, "voices": [{"id": i, "label": l} for i, l in VOICES] if tts == "edge" else []}


_local = {"model": None}
_local_lock = threading.Lock()


def _local_model():
    from faster_whisper import WhisperModel          # downloads the model once (about 150 MB for "base"), then works offline
    with _local_lock:
        if _local["model"] is None:
            _local["model"] = WhisperModel(os.environ.get("WHISPER_LOCAL_MODEL", "base"), device="cpu", compute_type="int8")
        return _local["model"]


def warm():
    """Load the offline listening model in the background at start-up, so the first answer is not slow."""
    if not demo.ENABLED and stt_kind() == "local":
        print("Preparing offline listening (the first time this downloads about 150 MB)...")
        threading.Thread(target=lambda: (_local_model(), print("Offline listening is ready.")), daemon=True).start()


def _local_transcribe(audio, lang):
    segments, _info = _local_model().transcribe(io.BytesIO(audio), language=lang[:2] if lang[:2] in ("en", "hi") else None,
                                                initial_prompt=HINT, vad_filter=True, beam_size=1, temperature=0.0)
    return " ".join(seg.text.strip() for seg in segments).strip()


def transcribe(audio, mime, lang):
    kind = stt_kind()
    if kind == "local":
        text = _local_transcribe(audio, lang)
        return "" if text.lower().strip(" .!,") in PHANTOMS and len(audio) < 80_000 else text
    if kind != "whisper":
        raise RuntimeError("Server listening is not set up. The browser's own recognition is used instead.")
    key = os.environ.get("GROQ_API_KEY", "").strip()
    if not key:
        raise RuntimeError("GROQ_API_KEY is not set in this terminal")
    mime = (mime or "audio/webm").split(";")[0].strip().lower()
    ext = {"audio/webm": "webm", "audio/ogg": "ogg", "audio/mp4": "mp4", "audio/wav": "wav", "audio/x-wav": "wav"}.get(mime)
    if not ext:
        raise RuntimeError("Unsupported audio type")
    data = {"model": WHISPER_MODEL, "temperature": "0", "response_format": "json", "prompt": HINT}
    if lang[:2] in ("en", "hi"):
        data["language"] = lang[:2]
    r = requests.post(WHISPER_URL, headers={"authorization": "Bearer " + key}, data=data,
                      files={"file": ("answer." + ext, audio, mime)}, timeout=60)
    if r.status_code != 200:
        raise RuntimeError(f"Whisper error {r.status_code}: {r.text[:160]}")
    try:
        text = (r.json().get("text") or "").strip()
    except ValueError:
        raise RuntimeError("Unexpected reply from the speech service")
    if text.lower().strip(" .!,") in PHANTOMS and len(audio) < 80_000:
        return ""
    return text


def speak(text, voice, lang):
    """Return mp3 bytes of `text` spoken in a natural voice."""
    import edge_tts
    text = " ".join(str(text).split())[:MAX_SPEAK_CHARS]
    if not text:
        raise RuntimeError("Nothing to say")
    voice = voice if voice in VOICE_IDS else DEFAULT_BY_LANG.get(lang, "en-IN-NeerjaNeural")

    async def run():
        out = []
        async for chunk in edge_tts.Communicate(text, voice, rate="+0%").stream():
            if chunk["type"] == "audio":
                out.append(chunk["data"])
        return b"".join(out)

    audio = asyncio.run(asyncio.wait_for(run(), timeout=25))
    if not audio:
        raise RuntimeError("The voice service returned no audio")
    return audio
