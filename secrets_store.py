"""
secrets_store.py - remembers your API keys on THIS computer, outside the project folder (so they can never be
committed to GitHub).

  1. The operating system's secure store (Windows Credential Manager, macOS Keychain, Linux Secret Service), via `keyring`.
  2. If that is not available: a private file in your home folder, ~/.pm_interview_coach/keys.json (not in the project).

Keys are read back into the program's environment at start-up, by variable name, so the rest of the app is unchanged.
"""
import json
import os
from pathlib import Path

SERVICE = "pm-interview-coach"
NAMES = ("GROQ_API_KEY", "ANTHROPIC_API_KEY", "OPENROUTER_API_KEY", "XAI_API_KEY")


def _fallback_path():
    return Path.home() / ".pm_interview_coach" / "keys.json"


def _keyring():
    try:
        import keyring
        return keyring
    except Exception:
        return None


def _read_file():
    try:
        data = json.loads(_fallback_path().read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _write_file(data):
    p = _fallback_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data), encoding="utf-8")
    try:
        os.chmod(p, 0o600)               # only you can read it (on Windows the home folder is already private to your account)
    except OSError:
        pass


def save(name, value):
    """Remember a key. Returns where it went: "keyring" or "file"."""
    kr = _keyring()
    if kr:
        try:
            kr.set_password(SERVICE, name, value)
            return "keyring"
        except Exception:
            pass
    data = _read_file(); data[name] = value; _write_file(data)
    return "file"


def load(name):
    kr = _keyring()
    if kr:
        try:
            v = kr.get_password(SERVICE, name)
            if v:
                return v
        except Exception:
            pass
    return _read_file().get(name) or None


def delete(name):
    kr = _keyring()
    if kr:
        try:
            kr.delete_password(SERVICE, name)
        except Exception:
            pass
    data = _read_file()
    if name in data:
        del data[name]; _write_file(data)


def load_into_env():
    """At start-up: make saved keys available, unless this terminal already set one."""
    for name in NAMES:
        if not os.environ.get(name, "").strip():
            v = load(name)
            if v:
                os.environ[name] = v
