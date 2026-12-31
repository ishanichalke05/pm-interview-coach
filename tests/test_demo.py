"""Public demo mode: per-visitor data, interview limit, closed settings. Run: py tests/test_demo.py"""
import os, sys, tempfile
from pathlib import Path
os.environ["DEMO"] = "1"; os.environ["MOCK"] = "1"; os.environ["DEMO_MAX_INTERVIEWS"] = "2"; os.environ["DEMO_DAILY_CAP"] = "4"
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import demo, app as A, llm, players
tmp = Path(tempfile.mkdtemp())
demo.BASE = tmp; demo.DIR = tmp / "visitors"; demo.USAGE = tmp / "usage.json"
A.BASE = Path(__file__).resolve().parent.parent
fails = []
def check(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name + (" " + str(extra) if (extra and not cond) else ""))
    if not cond: fails.append(name)

def visitor(): return A.app.test_client()
def interview(c):
    r = c.post("/api/chat", json={"history": [], "qtype": "Behavioral"}); q = r.get_json().get("q")
    return r, q

a, b = visitor(), visitor()
check("pages carry the demo script", b"/static/demo.js" in a.get("/").data)
check("visitor gets a cookie", any("vid=" in h and "HttpOnly" in h for h in visitor().get("/").headers.getlist("Set-Cookie")))
check("config page is closed", a.get("/config").status_code == 302)
check("saving settings is closed", a.post("/api/config", json={}).status_code == 403 and a.post("/api/model_test", json={}).status_code == 403)
check("reading config still works", a.get("/api/config").status_code == 200)
check("demo forces the free Groq model", llm.setting_for("chat")["provider"] == "groq" and llm.setting_for("judge")["provider"] == "groq")

check("no interview before a name", interview(a)[0].status_code == 429)
a.post("/api/profile", json={"name": "Asha"}); b.post("/api/profile", json={"name": "Ben"})
check("each visitor has their own profile", a.get("/api/profile").get_json()["name"] == "Asha" and b.get("/api/profile").get_json()["name"] == "Ben")
d = a.get("/api/demo").get_json(); check("2 interviews left at first", d["left"] == 2 and d["max"] == 2, d)
r, q = interview(a); check("first interview starts", r.status_code == 200 and a.get("/api/demo").get_json()["left"] == 1)
ans = ["I would clarify the goal.", "Users are commuters, so I prioritise.", "Metric is retention; risk is a trade-off."]
hist = [{"role": "assistant", "content": r.get_json()["reply"]}]
for t in ans:
    hist.append({"role": "user", "content": t}); hist.append({"role": "assistant", "content": "ok"})
f = a.post("/api/finish", json={"history": hist[:-1], "q": q}).get_json()
check("finishing grades and saves in own file", f.get("scored") and len(list(demo.DIR.glob("*.json"))) == 2, f)
check("history is private per visitor", len(a.get("/api/history").get_json()["items"]) == 1 and len(b.get("/api/history").get_json()["items"]) == 0)
check("no shared transcript file in demo", not (tmp / "transcripts").exists())
interview(a)
r3, _ = interview(a)
check("third interview is refused with a link", r3.status_code == 429 and "github.com" in r3.get_json()["error"], r3.get_json())
check("other visitor is not affected", interview(b)[0].status_code == 200)
c = visitor(); c.post("/api/profile", json={"name": "Cy"}); interview(c)
d4 = visitor(); d4.post("/api/profile", json={"name": "Di"}); r5, _ = interview(d4)
check("daily cap stops new interviews", r5.status_code == 429 and "today" in r5.get_json()["error"], r5.get_json())
check("a forged cookie is replaced", visitor().get("/", headers={"Cookie": "vid=../../etc"}).status_code == 200 and not any(".." in str(p) for p in demo.DIR.glob("*")))

# a failing model gives a friendly message with no provider details
llm.MOCK = False
def boom(*a, **k): raise RuntimeError("API error 429: rate_limit_exceeded sk-secret-details")
llm.call_claude = boom
e = visitor(); e.post("/api/profile", json={"name": "Eve"})
os.environ["DEMO_DAILY_CAP"] = "99"; demo.DAILY_CAP = 99
r = e.post("/api/chat", json={"history": [], "qtype": "Behavioral"})
check("model errors are friendly", r.status_code == 502 and "busy" in r.get_json()["error"] and "sk-" not in r.get_data(as_text=True), r.get_json())
print("\nALL PASS" if not fails else "\nFAILED: " + ", ".join(fails)); sys.exit(1 if fails else 0)
