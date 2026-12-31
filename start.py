"""
start.py - the one command to run the app:   py start.py

It installs what is missing and opens the app in your browser. You pick the model and paste your key on the start screen
(the key is remembered in your computer's secure store, never in the project folder).
"""
import os
import subprocess
import sys
import threading
import webbrowser
from pathlib import Path

HERE = Path(__file__).resolve().parent
os.chdir(HERE)

def install_if_needed():
    try:
        import flask, requests, edge_tts, keyring  # noqa: F401
    except ImportError:
        print("Installing what the app needs (one time)...")
        subprocess.check_call([sys.executable, "-m", "pip", "install", "-q", "-r", str(HERE / "requirements.txt")])


def main():
    install_if_needed()
    import app
    import llm
    print("\nPM Interview Coach is starting. The first time, connect your model and paste your key on the start screen; it is remembered.")
    print("Opening http://127.0.0.1:5000 in your browser. Press Ctrl+C in this window to stop.\n")
    import voice
    voice.warm()
    threading.Timer(1.5, lambda: webbrowser.open("http://127.0.0.1:5000")).start()
    app.app.run(host="127.0.0.1", port=5000, debug=False)


if __name__ == "__main__":
    main()
