"""Run before you push to GitHub: looks for API keys and personal data in the project files."""
import re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKIP_DIRS = {".git", ".venv", "venv", "__pycache__", "node_modules", "img"}
SKIP_FILES = {"check_repo.py"}
PATTERNS = {
    "Anthropic-style key": r"sk-ant-[A-Za-z0-9_\-]{10,}",
    "OpenAI/OpenRouter-style key": r"sk-[A-Za-z0-9_\-]{20,}",
    "xAI key": r"xai-[A-Za-z0-9]{20,}",
    "Groq key": r"gsk_[A-Za-z0-9]{20,}",
    "key assigned in code": r"(?i)(api[_-]?key|secret|token)\s*=\s*[\"'][A-Za-z0-9_\-]{16,}[\"']",
}
SHOULD_NOT_EXIST = ["config.json", "data", "transcripts", ".env"]
bad = 0
for name in SHOULD_NOT_EXIST:
    if (ROOT / name).exists():
        print(f"WARN  {name} exists. It must be listed in .gitignore (it holds your own data).")
gi = (ROOT / ".gitignore").read_text() if (ROOT / ".gitignore").exists() else ""
for need in ["data/", "transcripts/", ".env", "config.json"]:
    if need not in gi:
        print(f"WARN  .gitignore is missing {need}")
for f in ROOT.rglob("*"):
    if not f.is_file() or set(f.parts) & SKIP_DIRS or f.name in SKIP_FILES or f.suffix in {".png", ".zip", ".pyc"}:
        continue
    try:
        text = f.read_text(encoding="utf-8")
    except Exception:
        continue
    for label, pat in PATTERNS.items():
        for m in re.finditer(pat, text):
            if re.search(r"(?i)paste|your-key|example|placeholder|fake|test-not|dummy", m.group(0)): continue
            bad += 1
            print(f"FOUND {label} in {f.relative_to(ROOT)}: {m.group(0)[:8]}...")
print("\nNo keys found." if not bad else f"\n{bad} problem(s). Remove them and revoke any key that was exposed.")
sys.exit(1 if bad else 0)
