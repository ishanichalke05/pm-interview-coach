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


def choose():
    # If a key is already set in this terminal, just use it.
    for _, (prov, env, _label, _url) in CHOICES.items():
        if os.environ.get(env, "").strip():
            print(f"Using the {env} already set in this terminal.")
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


def main():
    install_if_needed()
    os.environ["COACH_PROVIDER"] = choose()          # must be set before the app loads
    import app
    import llm
    print(f"\nPM Interview Coach is starting with: {llm.describe('chat')}")
    print("Opening http://127.0.0.1:5000 in your browser. Press Ctrl+C in this window to stop.\n")
    threading.Timer(1.5, lambda: webbrowser.open("http://127.0.0.1:5000")).start()
    app.app.run(host="127.0.0.1", port=5000, debug=False)


if __name__ == "__main__":
    main()
