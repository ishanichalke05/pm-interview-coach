"""
grader.py - the judge. Reads a finished interview and scores the candidate on the skills that matter for that
question type, and writes a private model answer to compare with.

Real mode asks the model, with an anchored rubric and temperature 0 so grading is as repeatable as possible.
Mock mode uses a simple keyword counter, only so the game can be tested without API calls. It is NOT a real grader.
"""
import json
import re

import llm
from scoring import DIM_KEYS, DIM_LABEL, DIMENSIONS, TYPE_NOTES, applicable, type_of


def rubric_prompt(qtype, meta=None):
    weights = applicable(qtype)
    t = type_of(qtype)
    lines = []
    for d in DIMENSIONS:
        if d["key"] not in weights:
            continue
        note = TYPE_NOTES[t].get(d["key"], "")
        lines.append(f"- {d['key']} ({d['label']}, weight {weights[d['key']]}):\n    1 = {d['low']}\n    3 = {d['mid']}\n"
                     f"    5 = {d['high']}" + (f"\n    For this question type: {note}" if note else ""))
    skip = [k for k in DIM_KEYS if k not in weights]
    meta = meta or {}
    timing = ""
    if meta.get("timed"):
        used = round((meta.get("duration_s") or 0) / 60)
        timing = (f"\nThis was a timed interview ({meta.get('limit_min', 30)} minute limit). The candidate used about {used} minutes"
                  + (" and the interview ended because time ran out" if meta.get("ended_by") == "time" else "")
                  + ". If time ran out before they reached a recommendation, a metric or a risk, reflect that in the structure score.\n")
    return (
        f"You are a fair but demanding product management interview grader. You will read a mock {t} interview "
        "transcript and score only the CANDIDATE's lines, on each skill below, from 1 to 5.\n\n"
        + "\n".join(lines) + "\n\n"
        "Grading rules:\n"
        "- 3 is a solid, typical answer. 5 is rare and excellent. Do not inflate scores.\n"
        "- Judge the quality of the candidate's thinking and flow, not whether they reached one particular answer.\n"
        "- Do not reward length. A short, sharp answer can score higher than a long, rambling one.\n"
        "- Score only what the candidate actually said. Credit only what the transcript shows.\n"
        "- The transcript may come from speech recognition, so ignore small transcription errors.\n"
        f"- These skills do not apply to this question type, so give each null: {', '.join(skip) if skip else '(none)'}.\n"
        "- For each skill, give a short quote (under 25 words) from the candidate that justifies the score, or an "
        "empty string if there is nothing to quote.\n" + timing + "\n"
        "Return ONLY a JSON object with exactly these keys:\n"
        '{"scores": {' + ", ".join(f'"{k}": 1-5 or null' for k in DIM_KEYS) + "}, "
        '"evidence": {' + ", ".join(f'"{k}": "quote"' for k in DIM_KEYS) + "}, "
        '"strengths": ["up to 2 short strengths"], "tip": "one specific improvement for next time", '
        '"summary": "two sentences"}'
    )


def _validate(data, qtype):
    if not isinstance(data, dict) or not isinstance(data.get("scores"), dict):
        raise ValueError("The grader did not return scores")
    weights = applicable(qtype)
    scores = {}
    for key in DIM_KEYS:
        v = data["scores"].get(key)
        if key not in weights or v is None:
            scores[key] = None                         # not graded for this question type
        elif isinstance(v, (int, float)) and not isinstance(v, bool) and 1 <= v <= 5:
            scores[key] = round(v)
        else:
            raise ValueError(f"The grader gave an invalid score for {key}")
    if all(v is None for v in scores.values()):
        raise ValueError("The grader scored nothing")
    ev = data.get("evidence") if isinstance(data.get("evidence"), dict) else {}
    strengths = data.get("strengths") if isinstance(data.get("strengths"), list) else []
    return {
        "scores": scores,
        "evidence": {k: str(ev.get(k, ""))[:200] for k in DIM_KEYS},
        "strengths": [str(s)[:160] for s in strengths][:2],
        "tip": str(data.get("tip", ""))[:300],
        "summary": str(data.get("summary", ""))[:400],
    }


def _transcript(history):
    return "\n".join(("Interviewer" if m["role"] == "assistant" else "Candidate") + ": " + m["content"] for m in history)


def grade(history, question, qtype, meta=None):
    if llm.MOCK:
        return mock_grade(history, qtype)
    user = f"Question asked: {question or '(not recorded)'}\nQuestion type: {qtype or 'unknown'}\n\nTranscript:\n" + _transcript(history)
    last = None
    for _ in range(2):                       # smaller models sometimes break the JSON; try once more
        text = llm.call_claude(rubric_prompt(qtype, meta), [{"role": "user", "content": user}], temperature=0,
                               max_tokens=1400, role="judge")
        try:
            return _validate(json.loads(text[text.index("{"): text.rindex("}") + 1]), qtype)
        except (ValueError, KeyError, TypeError) as e:
            last = e
    raise RuntimeError("The judge model did not return valid scores twice. Try a stronger judge model. (" + str(last) + ")")


# ---------- private model answer ----------
def model_answer(history, q):
    """An outline of what a strong answer to this question looks like, and where the candidate's answer differed.
    Returns {"outline": [..], "differences": [..]}. Shown only after the interview, never during it."""
    if llm.MOCK:
        return {"outline": ["(mock) Clarify the goal and the user.", "(mock) Name the main problem and pick one.",
                            "(mock) Propose a focused first version.", "(mock) Define a success metric and a guardrail.",
                            "(mock) Name the main risk and what you would watch."],
                "differences": ["(mock) Compare this outline with your answer and note which step you skipped."]}
    kp = "\n".join("- " + k for k in q.get("key_points", [])) or "(none)"
    system = (
        "You are an expert product management interview coach. Write a model answer OUTLINE for the question below: "
        "the structure and key moves a strong candidate would use, in order, as 6 to 8 short numbered steps (one line each, "
        "with the reasoning in a few words). It is an outline to learn from, not a script, and there is no single right answer. "
        "Use only the case context for facts and numbers; do not invent others. Then write 'DIFFERENCES:' followed by 2 to 4 "
        "short bullet points saying where the candidate's actual answer differed from this outline (what they skipped or did well). "
        "Use exactly two headings, 'OUTLINE:' and 'DIFFERENCES:', and no other text."
    )
    user = (f"Question type: {q['type']}\nQuestion: {q['question']}\n\nCase context:\n{q.get('context', '')}\n\n"
            f"Points a strong answer may cover (for you only):\n{kp}\n\nTranscript:\n{_transcript(history)}")
    text = llm.call_claude(system, [{"role": "user", "content": user}], temperature=0.3, max_tokens=900, role="judge")
    head, _, tail = text.partition("DIFFERENCES:")
    clean = lambda block: [re.sub(r"^\s*(?:\d+[.)]|[-*\u2022])\s*", "", ln).strip() for ln in block.splitlines()
                           if ln.strip() and not ln.strip().upper().startswith("OUTLINE")]
    outline = [x[:300] for x in clean(head) if x][:10]
    diffs = [x[:300] for x in clean(tail) if x][:5]
    if not outline:
        raise ValueError("The model answer came back empty")
    return {"outline": outline, "differences": diffs}


# ---------- mock grader (testing only) ----------
_KEYS = {
    "clarifies": (("who is", "assum", "goal", "scope", "constraint"), ("clarify", "to start")),
    "structure": (("first", "second", "then", "finally", "step"), ("because", "so that")),
    "user_insight": (("user", "customer", "pain", "need"), ("segment", "persona")),
    "business": (("compet", "revenue", "market", "margin", "why now"), ("positioning", "advantage")),
    "prioritisation": (("prioriti", "focus on", "most important", "impact"), ("effort", "reach", "rice")),
    "metrics": (("metric", "kpi", "retention", "conversion", "measure"), ("guardrail", "north star")),
    "tradeoffs": (("trade-off", "tradeoff", "risk", "downside", "give up"), ("mitigat", "alternative")),
    "ownership": (("i decided", "i led", "i proposed", "i owned", "my role"), ("learned", "lesson")),
    "evidence": (("result", "outcome", "increased", "reduced", "%"), ("specifically", "for example")),
}


def mock_grade(history, qtype=None):
    answers = [m["content"] for m in history if m["role"] == "user"]
    text = " ".join(answers).lower()
    words = len(text.split())
    weights = applicable(qtype)
    scores, evidence = {}, {}
    for key in DIM_KEYS:
        if key not in weights:
            scores[key], evidence[key] = None, ""
            continue
        main, extra = _KEYS[key]
        s = 1 + (2 if any(k in text for k in main) else 0) + (1 if any(k in text for k in extra) else 0) + (1 if words > 80 else 0)
        scores[key] = min(5, s)
        evidence[key] = next((a for a in answers if any(k in a.lower() for k in main)), "")[:120]
    strengths = [DIM_LABEL[k] for k, v in scores.items() if v is not None and v >= 4][:2]
    return {"scores": scores, "evidence": evidence, "strengths": strengths,
            "tip": "(mock) Name your success metric earlier and say what you would give up.",
            "summary": "(mock) Scored by a keyword counter, not a real grader."}
