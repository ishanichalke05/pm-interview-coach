"""
demo.py - the public "try it" mode. It is OFF unless the host sets the environment variable DEMO=1.

What it changes (your own local copy is not affected):
  - every visitor gets an anonymous id in a cookie and their own small profile file, so people never see each other's data
  - the model is forced to Groq's free tier; the key is read from GROQ_API_KEY on the server, visitors never see it
  - each visitor gets a few free interviews (DEMO_MAX_INTERVIEWS) and the whole site has a daily cap (DEMO_DAILY_CAP)
  - the Configure page and anything that changes settings is closed
  - old visitor files are deleted after a few days
"""
import json
import os
import re
import threading
import time
from datetime import date
from pathlib import Path

from flask import g, has_request_context, request

ENABLED = os.environ.get("DEMO") == "1"


def _int(name, default):
    try:
        return max(0, int(os.environ.get(name, default)))
    except ValueError:
        return default


MAX_INTERVIEWS = _int("DEMO_MAX_INTERVIEWS", 3)    # free interviews per visitor
DAILY_CAP = _int("DEMO_DAILY_CAP", 100)            # interviews started across the whole site per day
CHAT_CALLS_PER_HOUR = _int("DEMO_CHAT_PER_HOUR", 80)
KEEP_DAYS = _int("DEMO_KEEP_DAYS", 3)
MODEL = os.environ.get("DEMO_MODEL", "llama-3.3-70b-versatile").strip()   # check Groq's model list, names change
REPO_URL = os.environ.get("DEMO_REPO_URL", "https://github.com/ishanichalke05/pm-interview-coach")
SETTING = {"provider": "groq", "model": MODEL, "base_url": ""}

BASE = Path(__file__).parent / "data"
DIR = BASE / "visitors"
USAGE = BASE / "demo_usage.json"
_lock = threading.Lock()
_calls = {}                  # visitor id -> list of recent chat call times (kept in memory)
_last_cleanup = [0.0]
VID_RE = re.compile(r"^[0-9a-f]{32}$")


# ---------- who is this visitor ----------
def start_request():
    """Called before every request. Sets g.vid from the cookie, or makes a new id."""
    vid = request.cookies.get("vid", "")
    g.new_vid = not VID_RE.match(vid)
    g.vid = os.urandom(16).hex() if g.new_vid else vid
    _cleanup()


def finish_response(resp):
    if getattr(g, "new_vid", False):
        resp.set_cookie("vid", g.vid, max_age=60 * 60 * 24 * 30, httponly=True, samesite="Lax", secure=request.is_secure)
    return resp


def players_path():
    """Where this visitor's profile lives. None means: use the normal single-user file."""
    if ENABLED and has_request_context() and getattr(g, "vid", None):
        return DIR / (g.vid + ".json")
    return None


def _cleanup():
    now = time.time()
    if now - _last_cleanup[0] < 3600:
        return
    _last_cleanup[0] = now
    if DIR.exists():
        for f in DIR.glob("*.json"):
            try:
                if now - f.stat().st_mtime > KEEP_DAYS * 86400:
                    f.unlink()
            except OSError:
                pass


# ---------- limits ----------
def _usage():
    try:
        u = json.loads(USAGE.read_text(encoding="utf-8"))
        if u.get("day") == date.today().isoformat():
            return u
    except (OSError, json.JSONDecodeError):
        pass
    return {"day": date.today().isoformat(), "started": 0}


def used_by(profile):
    return int((profile or {}).get("demo_started", 0))


def left_for(profile):
    return max(0, MAX_INTERVIEWS - used_by(profile))


def check_chat_rate():
    """Returns an error message if this visitor is sending too many requests, else None."""
    now = time.time()
    with _lock:
        recent = [t for t in _calls.get(g.vid, []) if now - t < 3600]
        if len(recent) >= CHAT_CALLS_PER_HOUR:
            _calls[g.vid] = recent
            return "You are going very fast. Please wait a few minutes and try again."
        recent.append(now)
        _calls[g.vid] = recent
    return None


def try_start(profile):
    """Count a new interview. Returns (ok, message). The caller saves the profile when ok."""
    if profile is None:
        return False, "Enter your name first."
    if left_for(profile) <= 0:
        return False, (f"You have used your {MAX_INTERVIEWS} free demo interviews. To keep practising, download the code "
                       f"and run it with your own key: {REPO_URL}")
    with _lock:
        u = _usage()
        if u["started"] >= DAILY_CAP:
            return False, "The free demo has reached its limit for today. Please come back tomorrow, or run your own copy: " + REPO_URL
        u["started"] += 1
        BASE.mkdir(parents=True, exist_ok=True)
        USAGE.write_text(json.dumps(u), encoding="utf-8")
    profile["demo_started"] = used_by(profile) + 1
    return True, ""


def friendly_error(e):
    """Hide provider details from visitors."""
    text = str(e)
    if "429" in text or "rate" in text.lower():
        return "The free model is busy right now. Please try again in a minute."
    return "The free demo model could not answer. Please try again in a moment."
