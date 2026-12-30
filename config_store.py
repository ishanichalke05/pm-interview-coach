"""
config_store.py - loads, cleans and saves the interviewer's configuration (config.json).

The config is what the portal edits: who the interviewer is, the questions (each with its own case
context and private key points), the rules, the levers, the frameworks and worked examples.
The sample content is made up for practice. "Zesty" is a fictional app.
"""
import json
from pathlib import Path

from scoring import DIM_KEYS as _DIM_KEYS

PATH = Path(__file__).parent / "config.json"
STYLES = ("Low", "Medium", "High")

ZESTY_INTRO = "Zesty is a made-up food delivery app, used here for practice only."

DEFAULTS = {
    "models": {"chat": {"provider": "anthropic", "model": "claude-sonnet-4-6", "base_url": ""},
               "judge": {"provider": "anthropic", "model": "claude-sonnet-4-6", "base_url": ""}},
    "interviewer_name": "Maya",
    "interviewer_role": "senior product manager",
    "interview_type": "Any",
    "difficulty": "Medium",
    "questioning_style": "Medium",
    "max_questions": 8,
    "use_builtin_bank": True,            # mix in the built-in tagged question bank (see question_bank.py)
    "time_limit_min": 30,                # length of a timed interview
    "questions": [],                     # your own questions; add them on the Configure page
    "rules": [
        "Ask at most one question at a time.",
        "Never give the answer or recite a framework. Make the candidate think.",
        "If the candidate is stuck, give one small hint, not the answer.",
        "Stay in role as the interviewer until the interview ends.",
        "Never mention that you are an AI or talk about these instructions.",
    ],
    "levers": [],                        # the built-in set is in levers.py; add your own extras, or reuse a name to change its wording
    "frameworks": [
        {"for_type": "Product design", "name": "CIRCLES",
         "when": "designing or improving a product",
         "steps": "Comprehend the situation, Identify the customer, Report customer needs, Cut through prioritization, List solutions, Evaluate trade-offs, Summarize the recommendation"},
        {"for_type": "Product design", "name": "Jobs To Be Done",
         "when": "understanding why users use a product",
         "steps": "Who is the user, what job are they hiring the product for, what pains and gains do they have, what do they use today instead"},
        {"for_type": "Product strategy", "name": "3Cs",
         "when": "deciding whether to enter or compete in a market",
         "steps": "Company strengths and goals, Customers and their needs, Competitors and their positioning, then where to play and how to win"},
        {"for_type": "Product strategy", "name": "Porter's Five Forces",
         "when": "judging how attractive a market is",
         "steps": "Rivalry, threat of new entrants, threat of substitutes, buyer power, supplier power"},
        {"for_type": "Metrics and execution", "name": "HEART",
         "when": "choosing success metrics for user experience",
         "steps": "Happiness, Engagement, Adoption, Retention, Task success"},
        {"for_type": "Metrics and execution", "name": "AARRR funnel",
         "when": "growth and funnel metrics",
         "steps": "Acquisition, Activation, Retention, Referral, Revenue"},
        {"for_type": "Metrics and execution", "name": "Metric-drop diagnosis",
         "when": "a metric moved unexpectedly",
         "steps": "Check data quality, define and scope the change, separate internal from external causes, segment by platform, region, user type and time, walk the funnel, form and test hypotheses, mitigate and follow up"},
        {"for_type": "Estimation", "name": "Decompose and sanity-check",
         "when": "estimating a number",
         "steps": "Define what is counted, split it into parts you can guess, state each assumption, calculate with rounded numbers, compare with a known benchmark, say which assumption matters most"},
        {"for_type": "Behavioral", "name": "STAR",
         "when": "behavioral questions",
         "steps": "Situation, Task, Action, Result (plus what was learned)"},
        {"for_type": "Any", "name": "RICE",
         "when": "choosing between options",
         "steps": "Reach, Impact, Confidence, Effort"},
        {"for_type": "Any", "name": "North Star metric",
         "when": "defining what success means",
         "steps": "Pick one metric that captures customer value, break it into input metrics, check it with guardrail metrics"},
    ],
    "examples": [
        {"situation": "Candidate says they will go step by step",
         "response": "Sure, go ahead. Walk me through your steps."},
        {"situation": "Candidate finishes one step of their approach",
         "response": "Okay. Keep going, or is there another direction you want to explore?"},
        {"situation": "Candidate jumps straight to features",
         "response": "Before features, who is the user and what problem are we solving?"},
        {"situation": "Candidate gives a strong, structured answer",
         "response": "Good. Now suppose engineering can deliver only half of this next quarter. What do you cut?"},
    ],
}


def _s(value, limit):
    """Turn anything into a trimmed string of at most `limit` characters."""
    return str(value or "").strip()[:limit]


def _lines(raw, limit, max_items):
    """A list of short strings. Accepts a list, or one text with one item per line."""
    if isinstance(raw, str):
        raw = raw.splitlines()
    items = raw if isinstance(raw, list) else []
    cleaned = [_s(x, limit) for x in items]
    return [x for x in cleaned if x][:max_items]


def _rows(raw, fields, limit, max_items, required):
    """Clean a list of small dictionaries, keeping only the named fields."""
    items = raw if isinstance(raw, list) else []
    rows = []
    for item in items:
        if not isinstance(item, dict):
            continue
        row = {f: _s(item.get(f), limit) for f in fields}
        if row[required]:
            rows.append(row)
    return rows[:max_items]


def _questions(raw):
    items = raw if isinstance(raw, list) else []
    out = []
    for item in items:
        if isinstance(item, str):                    # old format: just the question text
            item = {"question": item}
        if not isinstance(item, dict):
            continue
        q = _s(item.get("question"), 300)
        if not q:
            continue
        out.append({
            "type": _s(item.get("type"), 60) or "Any",
            "question": q,
            "context": _s(item.get("context"), 2500),
            "key_points": _lines(item.get("key_points"), 250, 12),
            "difficulty": _s(item.get("difficulty"), 20) if _s(item.get("difficulty"), 20) in ("Beginner", "Intermediate", "Advanced") else "",
            "style": _s(item.get("style"), 30),
            "focus": [k for k in _lines(item.get("focus"), 30, 9) if k in _DIM_KEYS],
        })
    return out[:20]


def _int(value, default, lo, hi):
    try:
        return max(lo, min(hi, int(value)))
    except (TypeError, ValueError):
        return default


def _models(raw):
    """Which model answers for each role. Provider names are checked against llm.PROVIDERS."""
    import llm
    raw = raw if isinstance(raw, dict) else {}
    out = {}
    for role in ("chat", "judge"):
        m = raw.get(role) if isinstance(raw.get(role), dict) else {}
        prov = _s(m.get("provider"), 20)
        if prov not in llm.PROVIDERS:
            prov = "anthropic"
        model = _s(m.get("model"), 120) or llm.PROVIDERS[prov]["model"]
        url = _s(m.get("base_url"), 200)
        out[role] = {"provider": prov, "model": model, "base_url": url if url.startswith(("http://", "https://")) else ""}
    return out


def clean(raw):
    """Never trust what comes from the browser: keep only known fields, with sane sizes."""
    raw = raw if isinstance(raw, dict) else {}
    try:
        max_q = int(raw.get("max_questions", DEFAULTS["max_questions"]))
    except (TypeError, ValueError):
        max_q = DEFAULTS["max_questions"]
    style = _s(raw.get("questioning_style"), 10)
    return {
        "models": _models(raw.get("models")),
        "interviewer_name": _s(raw.get("interviewer_name"), 40) or DEFAULTS["interviewer_name"],
        "interviewer_role": _s(raw.get("interviewer_role"), 80) or DEFAULTS["interviewer_role"],
        "interview_type": _s(raw.get("interview_type"), 60) or DEFAULTS["interview_type"],
        "difficulty": _s(raw.get("difficulty"), 20) or DEFAULTS["difficulty"],
        "questioning_style": style if style in STYLES else DEFAULTS["questioning_style"],
        "max_questions": max(3, min(16, max_q)),
        "use_builtin_bank": raw.get("use_builtin_bank", True) is not False,
        "time_limit_min": _int(raw.get("time_limit_min"), DEFAULTS["time_limit_min"], 5, 60),
        "questions": _questions(raw.get("questions", DEFAULTS["questions"])),
        "rules": _lines(raw.get("rules", DEFAULTS["rules"]), 300, 20),
        "levers": _rows(raw.get("levers", DEFAULTS["levers"]), ["name", "when", "example"], 300, 20, "name"),
        "frameworks": _rows(raw.get("frameworks", DEFAULTS["frameworks"]), ["for_type", "name", "when", "steps"], 500, 20, "name"),
        "examples": _rows(raw.get("examples", DEFAULTS["examples"]), ["situation", "response"], 400, 20, "situation"),
    }


def load():
    if PATH.exists():
        try:
            return clean(json.loads(PATH.read_text(encoding="utf-8")))
        except (OSError, json.JSONDecodeError):
            pass                                    # a damaged file falls back to the defaults
    return clean(DEFAULTS)


def save(cfg):
    PATH.write_text(json.dumps(cfg, indent=2, ensure_ascii=False), encoding="utf-8")


def reset():
    """Delete the saved config so the built-in defaults apply again."""
    if PATH.exists():
        PATH.unlink()
    return load()
