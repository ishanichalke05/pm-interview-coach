"""Connecting a model from the page: validation, the key is saved only outside the project, never echoed. Run: py tests/test_connect.py"""
import json, os, sys, tempfile
from pathlib import Path
home = Path(tempfile.mkdtemp()); os.environ["HOME"] = str(home); os.environ["USERPROFILE"] = str(home)
for k in ("GROQ_API_KEY", "ANTHROPIC_API_KEY", "OPENROUTER_API_KEY", "XAI_API_KEY", "COACH_PROVIDER", "DEMO", "MOCK"): os.environ.pop(k, None)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import app as A, config_store, llm, secrets_store
proj = Path(__file__).resolve().parent.parent
tmp = Path(tempfile.mkdtemp()); config_store.PATH = tmp / "config.json"
secrets_store._keyring = lambda: None            # test the file fallback; the OS store is tested with a fake below
fails = []
def check(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name + (" " + str(extra) if (extra and not cond) else ""))
    if not cond: fails.append(name)
c = A.app.test_client()
KEY = "gsk_FAKEKEY1234567890abcdefXYZ"

s = c.get("/api/model_status").get_json()
check("with no key the page is told to ask for one", s["key_set"] is False and s["provider"] == "groq" and not s["mock"], s)
check("bad provider, short key and spaces are refused", c.post("/api/connect", json={"provider": "x", "key": KEY}).status_code == 400 and c.post("/api/connect", json={"provider": "groq", "key": "abc"}).status_code == 400 and c.post("/api/connect", json={"provider": "groq", "key": "has space inside key"}).status_code == 400)
check("only this computer may enter keys", c.post("/api/connect", json={"provider": "groq", "key": KEY}, environ_base={"REMOTE_ADDR": "8.8.8.8"}).status_code == 403)

def bad(*a, **k): raise RuntimeError("API error 401: invalid key " + KEY)
llm.call_claude = bad
r = c.post("/api/connect", json={"provider": "groq", "key": KEY})
check("a wrong key is rejected and the error never contains the key", r.status_code == 400 and KEY not in r.get_data(as_text=True) and "[key]" in r.get_json()["error"], r.get_json())
check("a rejected key is not kept anywhere", "GROQ_API_KEY" not in os.environ and not (home / ".pm_interview_coach").exists() and not config_store.PATH.exists())

seen = {}
def good(system, messages, temperature=0, max_tokens=20, role="chat", setting=None): seen.update(setting=setting, key=os.environ.get("GROQ_API_KEY")); return "ready"
llm.call_claude = good
r = c.post("/api/connect", json={"provider": "groq", "key": KEY, "model": "my-model"})
check("a good key connects", r.status_code == 200 and r.get_json()["ok"] and seen["key"] == KEY and seen["setting"]["model"] == "my-model", r.get_json())
check("the key is never sent back", KEY not in r.get_data(as_text=True) and KEY not in c.get("/api/model_status").get_data(as_text=True) and KEY not in c.get("/api/config").get_data(as_text=True))
cfg = json.loads(config_store.PATH.read_text())
check("the saved settings hold the provider and model, not the key", cfg["models"]["chat"]["provider"] == "groq" and cfg["models"]["judge"]["model"] == "my-model" and KEY not in config_store.PATH.read_text())
s = c.get("/api/model_status").get_json(); check("the page now sees a ready model, with a saved key", s["key_set"] and s["saved"], s)
kf = home / ".pm_interview_coach" / "keys.json"
check("the key is saved in the home folder, not in the project", kf.exists() and KEY in kf.read_text())
leak = [str(p) for p in proj.rglob("*") if p.is_file() and p.suffix in {".py", ".json", ".md", ".html", ".js", ".txt", ".yaml"} and p.name != "test_connect.py" and KEY in p.read_text(errors="ignore")]
check("the key appears nowhere inside the project folder", not leak, leak)

# a fresh start: the key comes back by itself
os.environ.pop("GROQ_API_KEY"); secrets_store.load_into_env()
check("after a restart the saved key is loaded again", os.environ.get("GROQ_API_KEY") == KEY)
os.environ["GROQ_API_KEY"] = "from-the-terminal-123"; secrets_store.load_into_env()
check("a key set in the terminal wins over the saved one", os.environ["GROQ_API_KEY"] == "from-the-terminal-123")

# remember = off
os.environ.pop("GROQ_API_KEY"); secrets_store.delete("GROQ_API_KEY")
r = c.post("/api/connect", json={"provider": "groq", "key": KEY, "remember": False})
check("'remember' off keeps the key only in memory", r.get_json()["saved_in"] is None and secrets_store.load("GROQ_API_KEY") is None and os.environ.get("GROQ_API_KEY") == KEY)

# forget
c.post("/api/connect", json={"provider": "groq", "key": KEY})
r = c.post("/api/forget_key", json={"provider": "groq"})
check("forget removes it from memory and from disk", r.status_code == 200 and "GROQ_API_KEY" not in os.environ and secrets_store.load("GROQ_API_KEY") is None)
check("and the page asks for a key again", c.get("/api/model_status").get_json()["key_set"] is False)

# the operating-system store (Windows Credential Manager) is used when present
class FakeKR:
    store = {}
    def set_password(s, svc, name, v): FakeKR.store[(svc, name)] = v
    def get_password(s, svc, name): return FakeKR.store.get((svc, name))
    def delete_password(s, svc, name): FakeKR.store.pop((svc, name), None)
secrets_store._keyring = lambda: FakeKR()
check("the secure OS store is preferred when available", secrets_store.save("ANTHROPIC_API_KEY", "sk-ant-fake-1234567890") == "keyring" and secrets_store.load("ANTHROPIC_API_KEY") == "sk-ant-fake-1234567890" and "ANTHROPIC_API_KEY" not in (json.loads(kf.read_text()) if kf.exists() else {}))
secrets_store.delete("ANTHROPIC_API_KEY")

import demo
demo.ENABLED = True
check("the public demo never accepts keys", c.post("/api/connect", json={"provider": "groq", "key": KEY}).status_code == 403 and c.get("/api/model_status").get_json()["demo"])
print("\nALL PASS" if not fails else "\nFAILED: " + ", ".join(fails)); sys.exit(1 if fails else 0)
