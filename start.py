"""
start.py - the one command to run the app:   py start.py

It installs what is missing, asks which model you want, asks for your key (typed hidden, used only for this run,
never saved to any file), and opens the app in your browser.
"""
import getpass
import os
import subprocess
import sys
import threading
import webbrowser
from pathlib import Path

HERE = Path(__file__).resolve().parent
os.chdir(HERE)

CHOICES = {
    "1": ("groq", "GROQ_API_KEY", "FREE (Groq, open-source model)", "https://console.groq.com/keys"),
    "2": ("anthropic", "ANTHROPIC_API_KEY", "Claude (best grading, paid)", "https://console.anthropic.com/settings/keys"),
}


def install_if_needed():
    try:
        import flask, requests  # noqa: F401
    except ImportError:
        print("Installing what the app needs (one time)...")
        subprocess.check_call([sys.executable, "-m", "pip", "install", "-q", "-r", str(HERE / "requirements.txt")])


def offer_offline_listening():
    """Voice without any key: Whisper running on this computer. Asked once; the answer is remembered in data/."""
    marker = HERE / "data" / ".asked_offline_listening"
    try:
        import importlib.util
        if marker.exists() or os.environ.get("GROQ_API_KEY", "").strip() or importlib.util.find_spec("faster_whisper"):
            return
    except Exception:
        return
    print("\nFor voice interviews, the free offline listening (Whisper on your computer, no key, about 300 MB) is more accurate")
    print("than your browser's listening. Without it, Chrome/Edge listening is used.")
    ans = input("Install it now? [y/N]: ").strip().lower()
    marker.parent.mkdir(exist_ok=True); marker.write_text("asked", encoding="utf-8")
    if ans == "y":
        try:
            subprocess.check_call([sys.executable, "-m", "pip", "install", "-q", "faster-whisper"])
            print("Installed. The first voice interview downloads the listening model (about 150 MB).")
        except subprocess.CalledProcessError:
            print("Could not install it. The browser's listening will be used instead.")


def choose():
    # If a key is already set in this terminal, just use it.
    for _, (prov, env, label, _url) in CHOICES.items():
        if os.environ.get(env, "").strip():
            print(f"Using the {env} already set in this terminal ({label}). To pick a different model, open a new terminal window.")
            return prov
    print("\nWhich model do you want to use?")
    for k, (_, _, label, _) in CHOICES.items():
        print(f"  {k}) {label}")
    pick = input("Type 1 or 2 and press Enter [1]: ").strip() or "1"
    if pick not in CHOICES:
        sys.exit("Please type 1 or 2.")
    prov, env, label, url = CHOICES[pick]
    print(f"\nGet a key here (sign in, click 'Create API key'): {url}")
    key = getpass.getpass("Paste your key here (it stays hidden) and press Enter: ").strip()
    if not key:
        sys.exit("No key entered. Run  py start.py  again when you have one.")
    os.environ[env] = key
    if prov == "anthropic" and not os.environ.get("GROQ_API_KEY", "").strip():
        print("\nOptional: a FREE Groq key makes voice interviews listen much more accurately (Whisper).")
        extra = getpass.getpass("Paste a Groq key (https://console.groq.com/keys), or just press Enter to skip: ").strip()
        if extra:
            os.environ["GROQ_API_KEY"] = extra
    return prov


def fix_saved_models(prov):
    """A model saved on the Configure page overrides the default. If it points at a provider whose key is not set
    in this terminal, switch it to the provider chosen here, so you never get 'GROQ_API_KEY is not set'."""
    import json
    import llm
    path = HERE / "config.json"
    if not path.exists():
        return
    try:
        cfg = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return
    changed = False
    for role in ("chat", "judge"):
        m = (cfg.get("models") or {}).get(role)
        if not isinstance(m, dict):
            continue
        env = llm.PROVIDERS.get(m.get("provider"), {}).get("key_env")
        if env and not os.environ.get(env, "").strip() and m.get("provider") != prov:
            cfg["models"][role] = {"provider": prov, "model": llm.PROVIDERS[prov]["model"], "base_url": ""}
            changed = True
    if changed:
        path.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
        print("Your saved model pointed at a provider with no key here, so it was switched to " + llm.PROVIDERS[prov]["label"] + ".")


def main():
    install_if_needed()
    prov = choose()
    os.environ["COACH_PROVIDER"] = prov              # must be set before the app loads
    fix_saved_models(prov)
    offer_offline_listening()
    import app
    import llm
    print(f"\nPM Interview Coach is starting with: {llm.describe('chat')}")
    print("Opening http://127.0.0.1:5000 in your browser. Press Ctrl+C in this window to stop.\n")
    import voice
    voice.warm()
    threading.Timer(1.5, lambda: webbrowser.open("http://127.0.0.1:5000")).start()
    app.app.run(host="127.0.0.1", port=5000, debug=False)


if __name__ == "__main__":
    main()
