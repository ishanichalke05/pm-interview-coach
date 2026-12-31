"""Server side of voice: capabilities, Whisper forwarding, natural voice endpoint, limits. Run: py tests/test_voice.py"""
import os, sys
from pathlib import Path
os.environ["MOCK"] = "1"; os.environ.pop("DEMO", None); os.environ["GROQ_API_KEY"] = "test-not-a-real-key"
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import app as A, voice
fails = []
def check(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name + (" " + str(extra) if (extra and not cond) else ""))
    if not cond: fails.append(name)
c = A.app.test_client()

caps = c.get("/api/voice_caps").get_json()
check("whisper listening is on when a Groq key exists", caps["stt"] == "whisper")
check("voice list is offered with natural voices", caps["tts"] == "edge" and len(caps["voices"]) == 8, caps["tts"])
os.environ.pop("GROQ_API_KEY"); check("no key means the browser listens instead", c.get("/api/voice_caps").get_json()["stt"] == "browser")
os.environ["GROQ_API_KEY"] = "test-not-a-real-key"

# offline Whisper (faster-whisper) on this computer: used when there is no Groq key
class Seg:
    def __init__(s, t): s.text = t
class FakeModel:
    def transcribe(s, f, **kw): FakeModel.kw = kw; return [Seg(" I would start "), Seg("with commuters. ")], None
voice._local_available = lambda: True
voice._local_model = lambda: FakeModel()
os.environ.pop("GROQ_API_KEY")
check("no Groq key but offline Whisper installed: it listens locally", c.get("/api/voice_caps").get_json()["stt"] == "local")
r = c.post("/api/transcribe?lang=hi-IN", data=b"x" * 5000, headers={"Content-Type": "audio/webm"})
check("offline Whisper transcribes without any key", r.status_code == 200 and r.get_json()["text"] == "I would start with commuters." and FakeModel.kw["language"] == "hi" and FakeModel.kw["vad_filter"], r.get_json())
voice._local_available = lambda: False
check("neither key nor offline Whisper: the browser listens", c.get("/api/voice_caps").get_json()["stt"] == "browser")
check("and the transcribe endpoint says so clearly", c.post("/api/transcribe", data=b"x" * 100, headers={"Content-Type": "audio/webm"}).status_code == 502)
voice._local_available = lambda: True
os.environ["GROQ_API_KEY"] = "test-not-a-real-key"; os.environ["COACH_STT"] = "local"
check("COACH_STT=local prefers offline even with a key", c.get("/api/voice_caps").get_json()["stt"] == "local")
os.environ.pop("COACH_STT"); voice._local_available = lambda: False

calls = []
class R:
    def __init__(s, text="  I would start with commuters.  ", code=200): s.status_code = code; s._t = text; s.text = text
    def json(s): return {"text": s._t}
def fake_post(url, headers=None, data=None, files=None, timeout=0):
    calls.append((url, headers, data, files)); return R(fake_post.text, fake_post.code)
fake_post.text = "  I would start with commuters.  "; fake_post.code = 200
voice.requests.post = fake_post

r = c.post("/api/transcribe?lang=en-IN", data=b"x" * 5000, headers={"Content-Type": "audio/webm;codecs=opus"})
check("audio is sent to Whisper and the text comes back trimmed", r.status_code == 200 and r.get_json()["text"] == "I would start with commuters.", r.get_json())
url, headers, data, files = calls[-1]
check("the key goes in a header, the language and model are set", headers["authorization"].startswith("Bearer ") and data["language"] == "en" and data["model"] == voice.WHISPER_MODEL and "product manager" in data["prompt"])
check("the key is never in the reply", "test-not-a-real-key" not in r.get_data(as_text=True))
check("empty audio is refused", c.post("/api/transcribe", data=b"", headers={"Content-Type": "audio/webm"}).status_code == 400)
check("huge audio is refused", c.post("/api/transcribe", data=b"x" * (voice.MAX_AUDIO_BYTES + 1), headers={"Content-Type": "audio/webm"}).status_code == 400)
check("odd file types are refused", c.post("/api/transcribe", data=b"x" * 100, headers={"Content-Type": "text/html"}).status_code == 502)
fake_post.text = "Thank you."
check("Whisper's phantom 'Thank you.' on near-silence is dropped", c.post("/api/transcribe", data=b"x" * 3000, headers={"Content-Type": "audio/webm"}).get_json()["text"] == "")
fake_post.text = "ok"; fake_post.code = 429
r = c.post("/api/transcribe", data=b"x" * 3000, headers={"Content-Type": "audio/webm"})
check("a Whisper error becomes a 502 with a message", r.status_code == 502 and "429" in r.get_json()["error"])

import edge_tts
class FakeComm:
    def __init__(s, text, voice, rate="+0%"): FakeComm.last = (text, voice)
    async def stream(s):
        yield {"type": "WordBoundary"}; yield {"type": "audio", "data": b"ID3abc"}; yield {"type": "audio", "data": b"def"}
edge_tts.Communicate = FakeComm
r = c.post("/api/speak", json={"text": "Hello there.", "voice": "en-IN-PrabhatNeural", "lang": "en-IN"})
check("speak returns mp3 bytes with the chosen voice", r.status_code == 200 and r.data == b"ID3abcdef" and FakeComm.last[1] == "en-IN-PrabhatNeural" and r.mimetype == "audio/mpeg")
c.post("/api/speak", json={"text": "Hi", "voice": "evil; rm -rf", "lang": "hi-IN"})
check("an unknown voice is replaced by the language default", FakeComm.last[1] == "hi-IN-SwaraNeural")
check("empty or huge text is refused", c.post("/api/speak", json={"text": ""}).status_code == 400 and c.post("/api/speak", json={"text": "a" * 2001}).status_code == 400)
class Boom(FakeComm):
    async def stream(s): raise RuntimeError("network down"); yield
edge_tts.Communicate = Boom
check("a voice-service failure is a clean 502 (the page falls back to the browser voice)", c.post("/api/speak", json={"text": "Hi"}).status_code == 502)

os.environ["COACH_TTS"] = "browser"
check("COACH_TTS=browser turns natural voices off", c.get("/api/voice_caps").get_json()["tts"] == "browser" and c.post("/api/speak", json={"text": "Hi"}).status_code == 501)
os.environ.pop("COACH_TTS")

import demo
demo.ENABLED = True
check("public demo uses the visitor's browser for voice", c.get("/api/voice_caps").get_json() == {"stt": "browser", "tts": "browser", "voices": []})
check("public demo closes the paid voice endpoints", c.post("/api/transcribe", data=b"x" * 100, headers={"Content-Type": "audio/webm"}).status_code == 403 and c.post("/api/speak", json={"text": "Hi"}).status_code == 403)
print("\nALL PASS" if not fails else "\nFAILED: " + ", ".join(fails)); sys.exit(1 if fails else 0)
