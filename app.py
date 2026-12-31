"""
app.py - the local web server for the PM Interview Coach.

Run:   py app.py            (real model, needs the API key for your chosen provider set in this terminal)
       py app.py --mock     (canned replies and a fake grader, no API calls, free)
Then open http://127.0.0.1:5000

This app is for one person. Your profile, every interview (transcript, scores, feedback and the model answer) are saved
in the data/ folder on this computer so you can look back at them on the History page.

Why a server at all? The browser must never hold your API key. The browser talks to this
server, and only this server talks to the model provider.
"""
import json
import os
from datetime import datetime
from pathlib import Path

from flask import Flask, Response, jsonify, redirect, request, send_from_directory

import config_store
import demo
import grader
import levers
import llm
import players
import question_bank
import secrets_store
import voice
from prompt_builder import render, time_note
from scoring import DIMENSIONS, TYPES, applicable, overall_score

BASE = Path(__file__).parent
TRANSCRIPTS = BASE / "transcripts" / "interviews.json"
START_CUE = "[The candidate has joined. Begin the interview.]"
MIN_ANSWERS_TO_SCORE = 3

app = Flask(__name__, static_folder="static", static_url_path="/static")
if not demo.ENABLED:
    secrets_store.load_into_env()          # keys you saved earlier from the start screen


def today():
    return datetime.now().date().isoformat()


# ---------- public demo mode (off unless DEMO=1 is set on the host) ----------
CLOSED_IN_DEMO = {"/config", "/api/config/reset", "/api/model_test", "/api/prompt", "/api/transcribe", "/api/speak", "/api/connect", "/api/forget_key"}


@app.before_request
def demo_gate():
    if not demo.ENABLED:
        return None
    demo.start_request()
    if request.path in CLOSED_IN_DEMO or (request.path == "/api/config" and request.method != "GET"):
        if request.path == "/config":
            return redirect("/")
        return jsonify({"error": "Settings are closed in the public demo."}), 403
    return None


@app.after_request
def demo_cookie(resp):
    return demo.finish_response(resp) if demo.ENABLED else resp


@app.get("/api/demo")
def api_demo():
    if not demo.ENABLED:
        return jsonify({"enabled": False})
    p = players.current()
    return jsonify({"enabled": True, "max": demo.MAX_INTERVIEWS, "left": demo.left_for(p), "has_profile": bool(p), "repo": demo.REPO_URL})


def page(name):
    if not demo.ENABLED:
        return send_from_directory("static", name)
    html = (BASE / "static" / name).read_text(encoding="utf-8").replace("</body>", '<script src="/static/demo.js"></script></body>')
    return Response(html, mimetype="text/html")


# ---------- pages ----------
@app.get("/")
def page_interview():
    return page("index.html")


@app.get("/config")
def page_config():
    return page("config.html")


@app.get("/history")
def page_history():
    return page("history.html")


# ---------- config API ----------
@app.get("/api/config")
def get_config():
    return jsonify(config_store.load())


@app.post("/api/config")
def post_config():
    cfg = config_store.clean(request.get_json(silent=True))
    config_store.save(cfg)
    return jsonify(cfg)


@app.post("/api/config/reset")
def reset_config():
    return jsonify(config_store.reset())


@app.get("/api/providers")
def api_providers():
    return jsonify(llm.provider_list())


@app.post("/api/model_test")
def api_model_test():
    """Try one tiny request with the settings on screen (not saved yet) so mistakes show up early."""
    body = request.get_json(silent=True) or {}
    setting = config_store.clean({"models": {"chat": body}})["models"]["chat"]
    if llm.MOCK:
        return jsonify({"ok": True, "reply": "(mock mode: no real call was made)"})
    try:
        reply = llm.call_claude("Reply with the single word: ready", [{"role": "user", "content": "Are you there?"}],
                                temperature=0, max_tokens=20, setting=setting)
        return jsonify({"ok": True, "reply": reply[:80]})
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)[:300]})


# ---------- connect a model from the page ----------
CONNECTABLE = ("groq", "anthropic", "openrouter", "xai")


@app.get("/api/model_status")
def api_model_status():
    if demo.ENABLED:
        return jsonify({"mock": False, "key_set": True, "demo": True, "label": "Free demo model", "model": "", "provider": "groq", "providers": []})
    s = llm.setting_for("chat")
    prov = llm.PROVIDERS.get(s["provider"], {})
    ready = (not prov.get("key_env")) or bool(os.environ.get(prov.get("key_env", ""), "").strip())
    return jsonify({"mock": llm.MOCK, "key_set": ready, "demo": False, "provider": s["provider"], "model": s["model"],
                    "saved": bool(prov.get("key_env")) and secrets_store.load(prov["key_env"]) is not None,
                    "label": prov.get("label", s["provider"]), "providers": [p for p in llm.provider_list() if p["id"] in CONNECTABLE]})


@app.post("/api/connect")
def api_connect():
    """Use a model from the start screen. The key is checked, then (if you ask) remembered on this computer in the
    operating system's secure store, outside the project folder. It is never sent back to the browser."""
    if request.remote_addr not in ("127.0.0.1", "::1"):
        return jsonify({"error": "Keys can only be entered on the computer that runs the app."}), 403
    body = request.get_json(silent=True) or {}
    prov = body.get("provider")
    key = str(body.get("key", "")).strip()
    if prov not in CONNECTABLE:
        return jsonify({"error": "Choose a model provider."}), 400
    if not (10 <= len(key) <= 400) or any(ch.isspace() for ch in key):
        return jsonify({"error": "That does not look like an API key. Paste it again without spaces."}), 400
    env = llm.PROVIDERS[prov]["key_env"]
    model = str(body.get("model", "")).strip()[:120] or llm.PROVIDERS[prov]["model"]
    setting = {"provider": prov, "model": model, "base_url": ""}
    previous = os.environ.get(env)
    os.environ[env] = key
    if not llm.MOCK:
        try:
            llm.call_claude("Reply with the single word: ready", [{"role": "user", "content": "Are you there?"}], temperature=0, max_tokens=20, setting=setting)
        except Exception as e:
            if previous is None:
                os.environ.pop(env, None)
            else:
                os.environ[env] = previous
            msg = str(e).replace(key, "[key]")[:240]
            hint = " Check the key was copied completely." if "401" in msg or "403" in msg else ""
            return jsonify({"error": "That did not work: " + msg + hint}), 400
    where = secrets_store.save(env, key) if body.get("remember", True) else None
    cfg = config_store.load()
    cfg["models"] = {"chat": dict(setting), "judge": dict(setting)}
    config_store.save(cfg)
    return jsonify({"ok": True, "label": llm.PROVIDERS[prov]["label"], "model": model, "saved_in": where})


@app.post("/api/forget_key")
def api_forget_key():
    """Remove the saved key for a provider (from this computer and from memory)."""
    if request.remote_addr not in ("127.0.0.1", "::1"):
        return jsonify({"error": "Only on the computer that runs the app."}), 403
    prov = (request.get_json(silent=True) or {}).get("provider")
    if prov not in CONNECTABLE:
        return jsonify({"error": "Unknown provider."}), 400
    env = llm.PROVIDERS[prov]["key_env"]
    secrets_store.delete(env)
    os.environ.pop(env, None)
    return jsonify({"ok": True})


@app.get("/api/bank")
def api_bank():
    """The question pool (your questions plus the built-in bank) with tags, for the Configure page."""
    cfg = config_store.load()
    return jsonify({"types": TYPES, "levers": [{k: lv.get(k) for k in ("name", "when", "types", "Beginner", "Intermediate", "Advanced")} for lv in levers.LEVERS],
                    "skills": [{"key": d["key"], "label": d["label"]} for d in DIMENSIONS], "questions": [{k: q[k] for k in ("id", "type", "question", "difficulty", "style", "focus", "source")}
                                                  for q in question_bank.pool(cfg)]})


@app.post("/api/prompt")
def post_prompt():
    """Render the prompt for the config in the request, without saving it (the 'preview' button)."""
    body = request.get_json(silent=True) or {}
    cfg = config_store.clean(body.get("config"))
    questions = question_bank.pool(cfg)
    key = body.get("q")
    if isinstance(key, dict):                                   # the page sends {type, question} for questions not saved yet
        key = question_bank._qid({"type": str(key.get("type", "")).strip()[:60] or "Any", "question": str(key.get("question", "")).strip()[:300]})
    q = question_bank.find(questions, key) or (questions[0] if questions else None)
    level = body.get("level") if body.get("level") in ("Beginner", "Intermediate", "Advanced") else None
    return jsonify({"prompt": render(cfg, q, level)})


# ---------- profile API ----------
@app.get("/api/profile")
def get_profile():
    p = players.current()
    return jsonify(players.summary(p, today()) if p else {"exists": False})


@app.post("/api/profile")
def make_profile():
    body = request.get_json(silent=True) or {}
    if players.current():
        return jsonify({"error": "A profile already exists"}), 409
    p = players.create(body.get("name"), today())
    if p is None:
        return jsonify({"error": "Please enter a name"}), 400
    return jsonify(players.summary(p, today()))


# ---------- interview API ----------
def clean_history(raw):
    """The browser sends the whole conversation each time (the API is stateless). Validate it."""
    if not isinstance(raw, list) or len(raw) > 80:
        return None
    history = []
    for m in raw:
        if not isinstance(m, dict) or m.get("role") not in ("user", "assistant"):
            return None
        text = str(m.get("content", "")).strip()[:3000]
        if not text:
            return None
        history.append({"role": m["role"], "content": text})
    return history


def number(value, default=0, lo=0, hi=10 ** 6):
    try:
        return max(lo, min(hi, float(value)))
    except (TypeError, ValueError):
        return default


def mock_reply(cfg, history, q, level):
    turns = sum(1 for m in history if m["role"] == "assistant")
    if turns == 0:
        tag = f" [{level}]" if level else ""
        return f"(mock) Hi, I'm {cfg['interviewer_name']}{tag}. Let's begin. {q['question'] if q else 'Tell me about a product you admire.'}"
    if turns >= cfg["max_questions"]:
        return "(mock) Thank you. Strengths: clear structure, good user focus. To improve: metrics, trade-offs."
    if turns % 2 == 1:
        return "(mock) Go on, keep going."
    return "(mock) Thanks. How would you measure whether that worked?"


@app.post("/api/chat")
def chat():
    body = request.get_json(silent=True) or {}
    history = clean_history(body.get("history", []))
    if history is None:
        return jsonify({"error": "Invalid conversation history"}), 400
    cfg = config_store.load()
    profile = players.current()
    if demo.ENABLED:
        msg = demo.check_chat_rate()
        if not msg and not history:                           # first turn of a new interview: count it
            ok, msg = demo.try_start(profile)
            if ok:
                players.save_profile(profile)
                msg = None
        if msg:
            return jsonify({"error": msg}), 429
    level = profile["level"] if profile else None             # None before the first (placement) interview
    questions = question_bank.pool(cfg)
    q = question_bank.find(questions, body.get("q"))
    aimed = None
    if q is None and questions:                               # first turn: pick a question and keep it for the whole interview
        weakest = None
        if profile and body.get("focus", True):
            weakest = (players.summary(profile, today()).get("weakest") or {}).get("key")
        want = body.get("qtype") if body.get("qtype") in TYPES else cfg["interview_type"]
        q = question_bank.choose(questions, level or "Intermediate", want, weakest, players.recent_question_ids(profile) if profile else ())
        if weakest and q and weakest in q["focus"]:
            aimed = weakest
    limit_s = int(cfg["time_limit_min"] * 60) if body.get("timed") else 0
    hint = time_note(number(body.get("elapsed_s")), limit_s)
    try:
        if llm.MOCK:
            reply = mock_reply(cfg, history, q, level)
        else:
            # The API needs the first message to come from the user side, so we always add a stage cue.
            messages = [{"role": "user", "content": START_CUE}] + history
            reply = llm.call_claude(render(cfg, q, level, hint), messages, temperature=0.5, max_tokens=300)
    except Exception as e:
        return jsonify({"error": demo.friendly_error(e) if demo.ENABLED else str(e)}), 502
    meta = {"type": q["type"], "difficulty": q["difficulty"], "style": q["style"], "aimed_at": aimed} if q else {}
    return jsonify({"reply": reply, "q": q["id"] if q else None, "level": level, "meta": meta})


def store_transcript(history, q, who):
    """Save a finished interview in the same shape analyzer.py reads: id, note, transcript."""
    lines = [("Interviewer" if m["role"] == "assistant" else "Candidate") + ": " + m["content"] for m in history]
    entry = {
        "id": "interview_" + datetime.now().strftime("%Y%m%d_%H%M%S"),
        "note": f"{q['type']}: {q['question']}" if q else "",
        "question": q["question"] if q else "",
        "player": who or "",
        "transcript": "\n".join(lines),
    }
    if demo.ENABLED:                                       # visitors' answers are kept only in their own small profile file
        return entry, 1
    TRANSCRIPTS.parent.mkdir(exist_ok=True)
    existing = []
    if TRANSCRIPTS.exists():
        try:
            existing = json.loads(TRANSCRIPTS.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            existing = []
    existing.append(entry)
    TRANSCRIPTS.write_text(json.dumps(existing, indent=2, ensure_ascii=False), encoding="utf-8")
    return entry, len(existing)


@app.post("/api/finish")
def finish():
    """End an interview: save it, grade it, write the model answer, and (unless practice) update your progress."""
    body = request.get_json(silent=True) or {}
    history = clean_history(body.get("history", []))
    if not history:
        return jsonify({"error": "Nothing to save"}), 400
    cfg = config_store.load()
    q = question_bank.find(question_bank.pool(cfg), body.get("q"))
    profile = players.current()
    practice = bool(body.get("practice")) or profile is None

    entry, count = store_transcript(history, q, profile["name"] if profile else "")
    out = {"saved": entry["id"], "file": "transcripts/interviews.json", "count": count, "scored": False, "practice": practice}

    answers = sum(1 for m in history if m["role"] == "user")
    if answers < MIN_ANSWERS_TO_SCORE:
        out["reason"] = f"Saved, but not graded: answer at least {MIN_ANSWERS_TO_SCORE} times to get a score."
        return jsonify(out)

    question, qtype = (q["question"], q["type"]) if q else ("", "")
    meta = {"timed": bool(body.get("timed")), "limit_min": cfg["time_limit_min"], "duration_s": number(body.get("duration_s")),
            "ended_by": body.get("ended_by") if body.get("ended_by") in ("user", "time") else "user"}
    try:
        feedback = grader.grade(history, question, qtype, meta)
    except Exception as e:
        out["reason"] = f"Saved, but the grader failed, so nothing was scored: {e}"
        return jsonify(out)
    try:
        model = grader.model_answer(history, q) if q else None
    except Exception:
        model = None                                            # the model answer is a bonus; never block the score on it

    score = overall_score(feedback["scores"], qtype)
    details = {"id": entry["id"], "ts": datetime.now().isoformat(timespec="seconds"), "date": today(),
               "question_id": q["id"] if q else None, "question": question, "type": qtype,
               "difficulty": q["difficulty"] if q else "", "style": q["style"] if q else "",
               "interviewer_level": profile["level"] if profile else None,
               "transcript": history, "score": score, "scores": feedback["scores"], "evidence": feedback["evidence"],
               "strengths": feedback["strengths"], "tip": feedback["tip"], "summary": feedback["summary"],
               "model_answer": model, "duration_s": int(meta["duration_s"]), "timed": meta["timed"],
               "ended_by": meta["ended_by"], "practice": practice}

    if practice:
        result = {"score": score, "events": ["Practice interview: your level and stars did not change."], "points": 0,
                  "star_earned": False, "level_before": profile["level"] if profile else None,
                  "level_after": profile["level"] if profile else None,
                  "stars_before": profile["stars"] if profile else 0, "stars_after": profile["stars"] if profile else 0}
        if profile:
            players.add_practice(profile, details)
            players.save_profile(profile)
    else:
        result = players.apply_result(profile, entry["id"], question, qtype, score, feedback["scores"], today())
        profile["interviews"][-1].update({k: v for k, v in details.items() if k not in ("level_after",)})
        players.save_profile(profile)

    weights = applicable(qtype)
    out.update({"scored": True, "result": result, "feedback": feedback, "model_answer": model,
                "dimensions": [{"key": d["key"], "label": d["label"], "weight": weights[d["key"]]} for d in DIMENSIONS if d["key"] in weights],
                "profile": players.summary(profile, today()) if profile else None})
    return jsonify(out)


# ---------- voice API ----------
@app.get("/api/voice_caps")
def api_voice_caps():
    return jsonify(voice.caps())


@app.post("/api/transcribe")
def api_transcribe():
    """Raw audio in the request body, text out. Used by the voice interview."""
    audio = request.get_data(cache=False)
    if not audio or len(audio) > voice.MAX_AUDIO_BYTES:
        return jsonify({"error": "No audio, or it is too long."}), 400
    try:
        text = voice.transcribe(audio, request.headers.get("Content-Type", ""), request.args.get("lang", "en-IN"))
    except Exception as e:
        return jsonify({"error": str(e)}), 502
    return jsonify({"text": text})


@app.post("/api/speak")
def api_speak():
    body = request.get_json(silent=True) or {}
    text = str(body.get("text", "")).strip()
    if not text or len(text) > 2000:
        return jsonify({"error": "Nothing to say, or too long."}), 400
    if voice.caps()["tts"] != "edge":
        return jsonify({"error": "Natural voices are not available."}), 501
    try:
        audio = voice.speak(text, body.get("voice"), str(body.get("lang", "en-IN")))
    except Exception as e:
        return jsonify({"error": str(e)[:160]}), 502
    return Response(audio, mimetype="audio/mpeg")


# ---------- history API ----------
def all_records(p):
    recs = [dict(r, practice=r.get("practice", False)) for r in p["interviews"]] + [dict(r, practice=True) for r in p.get("practice", [])]
    return sorted(recs, key=lambda r: r.get("ts", r["date"]), reverse=True)


@app.get("/api/history")
def api_history():
    p = players.current()
    if not p:
        return jsonify({"exists": False, "items": []})
    items = [{"id": r["id"], "ts": r.get("ts", r["date"]), "date": r["date"], "question": r.get("question", ""), "type": r.get("type", ""),
              "score": r.get("score"), "practice": r["practice"], "level_after": r.get("level_after"),
              "star_earned": r.get("star_earned", False), "duration_s": r.get("duration_s"), "timed": r.get("timed", False)}
             for r in all_records(p)]
    return jsonify({"exists": True, "profile": players.summary(p, today()), "items": items})


@app.get("/api/history/<rid>")
def api_history_one(rid):
    p = players.current()
    rec = next((r for r in all_records(p) if r["id"] == rid), None) if p else None
    if rec is None:
        return jsonify({"error": "No such interview"}), 404
    weights = applicable(rec.get("type"))
    rec["dimensions"] = [{"key": d["key"], "label": d["label"], "weight": weights[d["key"]]} for d in DIMENSIONS if d["key"] in weights]
    return jsonify(rec)


if __name__ == "__main__":
    mode = "MOCK mode (no API calls, fake grader)" if llm.MOCK else ("live mode. Interviewer: " + llm.describe("chat") + ". Judge: " + llm.describe("judge"))
    print(f"PM Interview Coach running in {mode}")
    print("Open http://127.0.0.1:5000 in Chrome or Edge. Press Ctrl+C to stop.")
    voice.warm()
    app.run(host="127.0.0.1", port=5000, debug=False)   # 127.0.0.1 = only this computer can reach it
