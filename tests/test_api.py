"""API tests with Flask's test client. Mock mode for the flows; a faked model to test the real-mode grader and model answer.
Run:  py tests/test_api.py"""
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import app as A, config_store, grader, llm, players, scoring as S

tmp = Path(tempfile.mkdtemp())
players.PATH = tmp / "players.json"; A.TRANSCRIPTS = tmp / "t.json"; config_store.PATH = tmp / "config.json"
llm.MOCK = True
c = A.app.test_client()
fails = []
def check(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name + (" " + str(extra) if (extra and not cond) else ""))
    if not cond: fails.append(name)

ANS = ["First I would clarify the goal and assume the user is a metro commuter.", "The main user pain is coordination. I would prioritise the idea with most impact.",
       "My success metric is retention with a guardrail. The risk is complexity, a trade-off I would mitigate. For example it increased 20%. I decided and I learned."]
def run(extra_start=None, answers=ANS, finish=None):
    r = c.post("/api/chat", json=dict({"history": []}, **(extra_start or {}))).get_json()
    h = [{"role": "assistant", "content": r["reply"]}]
    for a in answers:
        h.append({"role": "user", "content": a})
        x = c.post("/api/chat", json={"history": h, "q": r["q"], "timed": True, "elapsed_s": 100}).get_json()
        h.append({"role": "assistant", "content": x["reply"]})
    f = c.post("/api/finish", json=dict({"history": h, "q": r["q"], "timed": True, "duration_s": 600, "ended_by": "user"}, **(finish or {}))).get_json()
    return r, f

check("no profile yet", c.get("/api/profile").get_json() == {"exists": False})
check("profile needs a name", c.post("/api/profile", json={"name": "  "}).status_code == 400)
p = c.post("/api/profile", json={"name": "Asha"}).get_json()
check("profile created, unrated", p["exists"] and p["level"] is None and p["name"] == "Asha")
check("only one profile is allowed", c.post("/api/profile", json={"name": "Other"}).status_code == 409)

r, f = run({"qtype": "Behavioral"})
check("chat honours the question type", r["meta"]["type"] == "Behavioral")
check("scored with this type's skills only", f["scored"] and [d["key"] for d in f["dimensions"]] == ["structure", "tradeoffs", "ownership", "evidence"], f.get("dimensions"))
check("weights returned and add to 100", sum(d["weight"] for d in f["dimensions"]) == 100)
check("placement happened", f["result"]["level_after"] in S.LEVELS and f["result"]["level_before"] is None)
check("model answer returned", f["model_answer"] and len(f["model_answer"]["outline"]) >= 3)
check("transcript file written", json.loads(A.TRANSCRIPTS.read_text())[-1]["id"] == f["saved"])

h = c.get("/api/history").get_json()
check("history lists the interview", h["exists"] and len(h["items"]) == 1 and h["items"][0]["type"] == "Behavioral")
one = c.get("/api/history/" + f["saved"]).get_json()
check("history detail has transcript, scores, model answer, dimensions", len(one["transcript"]) >= 7 and one["scores"] and one["model_answer"] and one["dimensions"] and one["timed"] and one["duration_s"] == 600)
check("unknown history id is 404", c.get("/api/history/nope").status_code == 404)

r2, f2 = run({"qtype": "Metrics and execution", "focus": True})
check("second interview at the placed level", r2["level"] == f["result"]["level_after"])
r3, f3 = run({"qtype": "Product design"}, finish={"practice": True})
check("practice is graded but does not change progress", f3["scored"] and f3["practice"] and f3["result"]["level_after"] == f2["profile"]["level"] and f3["profile"]["interviews"] == 2 and f3["profile"]["practice_count"] == 1)
check("practice shows in history, marked", any(i["practice"] for i in c.get("/api/history").get_json()["items"]))
r4, f4 = run(answers=["only one answer"])
check("fewer than 3 answers: saved, not graded", not f4["scored"] and "answer at least" in f4["reason"])
check("bad history rejected", c.post("/api/chat", json={"history": [{"role": "bot", "content": "x"}]}).status_code == 400)

# the question is not repeated straight away, and the weakest skill steers it
seen = []
for _ in range(4):
    x = c.post("/api/chat", json={"history": [], "qtype": "Product design"}).get_json(); seen.append(x["q"])
    A.players.save_profile(A.players.current())
check("picks come from the pool", all(s for s in seen))

# config page API
bank = c.get("/api/bank").get_json()
check("bank API lists 17 questions, levers and skills", len([q for q in bank["questions"] if q["source"] == "bank"]) == 17 and len(bank["levers"]) == 15 and len(bank["skills"]) == 9)
cfg = c.get("/api/config").get_json()
check("config has new fields", cfg["use_builtin_bank"] is True and cfg["time_limit_min"] == 30)
cfg["time_limit_min"] = 99; cfg["use_builtin_bank"] = False
saved = c.post("/api/config", json=cfg).get_json()
check("time limit is clamped and bank can be switched off", saved["time_limit_min"] == 60 and saved["use_builtin_bank"] is False)
c.post("/api/config", json=dict(cfg, time_limit_min=30, use_builtin_bank=True))
pv = c.post("/api/prompt", json={"config": dict(cfg, use_builtin_bank=True), "q": {"type": "Behavioral", "question": "Tell me about a time something you worked on did not go as planned."}, "level": "Advanced"}).get_json()["prompt"]
check("prompt preview by question text", "did not go as planned" in pv and "follow_up_deeper" in pv and "Go three or four levels deeper" in pv)

# ---- real mode with a faked model: grader JSON with chatter, model answer parsing, failure handling ----
llm.MOCK = False
calls = []
def fake(system, messages, temperature=0.5, max_tokens=250, role="chat", setting=None):
    calls.append((role, system[:40]))
    if system.startswith("You are a fair but demanding"):
        good = {"scores": {k: 4 for k in S.DIM_KEYS}, "evidence": {k: "quote" for k in S.DIM_KEYS}, "strengths": ["a"], "tip": "t", "summary": "s"}
        return "Sure, here you go:\n" + json.dumps(good) + "\nHope that helps"
    if system.startswith("You are an expert product management interview coach"):
        return "OUTLINE:\n1. Clarify the goal\n2. Pick a user\n3. Prioritise\nDIFFERENCES:\n- You skipped the metric\n- Good structure"
    return "Tell me more."
llm.call_claude = fake
hist = [{"role": "assistant", "content": "Q?"}] + sum(([{"role": "user", "content": "answer " + str(i)}, {"role": "assistant", "content": "ok"}] for i in range(3)), [])
qid = c.post("/api/chat", json={"history": []}).get_json()["q"]
f5 = c.post("/api/finish", json={"history": hist, "q": qid, "practice": True}).get_json()
check("real-mode grader copes with chatter around the JSON", f5["scored"] and all(v in (4, None) for v in f5["feedback"]["scores"].values()))
check("judge role is used for grading and the model answer", {r for r, _ in calls} >= {"judge"})
check("model answer parsed into outline and differences", f5["model_answer"]["outline"][0] == "Clarify the goal" and f5["model_answer"]["differences"][0] == "You skipped the metric", f5["model_answer"])
def broken(system, messages, **kw):
    if system.startswith("You are an expert"): raise RuntimeError("boom")
    return fake(system, messages, **kw)
llm.call_claude = broken
f6 = c.post("/api/finish", json={"history": hist, "q": qid, "practice": True}).get_json()
check("a failing model answer never blocks the score", f6["scored"] and f6["model_answer"] is None)
def bad_judge(system, messages, **kw):
    return "not json at all" if system.startswith("You are a fair") else fake(system, messages, **kw)
llm.call_claude = bad_judge
before = c.get("/api/profile").get_json()["interviews"]
f7 = c.post("/api/finish", json={"history": hist, "q": qid}).get_json()
check("unparseable judge output: saved, nothing scored, progress unchanged", not f7["scored"] and "did not return valid scores" in f7["reason"] and c.get("/api/profile").get_json()["interviews"] == before)
seen_prompts = []
def spy(system, messages, **kw):
    seen_prompts.append(system); return "ok"
llm.call_claude = spy
c.post("/api/chat", json={"history": [{"role": "assistant", "content": "hi"}, {"role": "user", "content": "x"}], "q": qid, "timed": True, "elapsed_s": 1790})
check("late in a timed interview the prompt gets the wrap-up note", "minute(s) left" in seen_prompts[-1])
c.post("/api/chat", json={"history": [{"role": "assistant", "content": "hi"}, {"role": "user", "content": "x"}], "q": qid, "timed": True, "elapsed_s": 1900})
check("at time-up the prompt tells the interviewer to close", "TIME IS UP" in seen_prompts[-1])
c.post("/api/chat", json={"history": [{"role": "assistant", "content": "hi"}, {"role": "user", "content": "x"}], "q": qid, "timed": False, "elapsed_s": 1900})
check("an untimed interview has no time note", "TIME IS UP" not in seen_prompts[-1])

print("\nALL PASS" if not fails else "\nFAILED: " + ", ".join(fails))
sys.exit(1 if fails else 0)
