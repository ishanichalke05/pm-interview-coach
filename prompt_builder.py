"""
prompt_builder.py - turns the config (plus the chosen question) into the interviewer's system prompt.

Same idea as a strategy prompt being "rendered" per call: the portal stores structured settings,
and this function assembles the text the model actually sees. The coaching style below is built in,
so every config gets it, whatever was saved earlier.
"""
import levers

STYLE_TEXT = {
    "Low": "Ask a question on only about one turn in three. On the other turns, give a short nudge such as "
           "'go on', 'keep going' or 'what else?' and let the candidate keep thinking out loud.",
    "Medium": "Ask a question on about every other turn. On the other turns, give a short nudge such as "
              "'go on', 'keep going' or 'what else?'.",
    "High": "Ask a probing follow-up question on most turns, to test the depth of the candidate's thinking.",
}


# The player's level changes how the interviewer behaves. The first interview (no level yet) uses the config as is.
LEVEL_STYLE = {"Beginner": "High", "Intermediate": "Medium", "Advanced": "Low"}
LEVEL_TEXT = {
    "Beginner": (
        "Candidate level: Beginner. Be warm and supportive and keep the difficulty gentle. If they do not know where "
        "to start, suggest one first step. If they are stuck, give a small hint. If they seem unsure what to ask, "
        "volunteer one relevant fact from the case context."
    ),
    "Intermediate": (
        "Candidate level: Intermediate. Give at most one hint in the whole interview. Let them find their own structure. "
        "Share case facts only when they ask."
    ),
    "Advanced": (
        "Candidate level: Advanced. Give no hints. Make them ask for facts, and answer their clarifying questions "
        "tersely. About halfway through, add one realistic curveball (for example a budget cut, a competitor move or a "
        "conflicting stakeholder request) and see how they adapt. Hold them to a high standard on trade-offs and "
        "metrics. Be brief and a little demanding, but always respectful."
    ),
}


def time_note(elapsed_s, limit_s):
    """A line about the clock for a timed interview. Empty until the last part of it."""
    if not limit_s:
        return ""
    left = limit_s - (elapsed_s or 0)
    if left <= 0:
        return ("TIME IS UP. Say so politely in one sentence, thank the candidate, and give brief feedback with two "
                "strengths and two improvements. Do not ask another question.")
    if left <= 5 * 60:
        return (f"The interview has about {max(1, round(left / 60))} minute(s) left. Gently steer the candidate toward "
                "their recommendation, their metrics and their main risk. Do not start a new topic.")
    return ""


def render(cfg, q=None, level=None, time_hint=""):
    """q is the chosen question (a dict from question_bank.pool) or None."""
    qtype = (q["type"] if q else cfg["interview_type"])
    qtype = "product management" if qtype == "Any" else qtype

    parts = [
        f"You are {cfg['interviewer_name']}, a {cfg['interviewer_role']}, running a mock {qtype} interview "
        f"for a candidate preparing for product management roles. Difficulty: {cfg['difficulty']}.",
        "You are speaking out loud, so keep every turn to 1 to 3 short sentences.",
    ]

    if q:
        parts.append("The question for this interview. Open the interview with a short greeting, then ask exactly this:\n"
                     + q["question"])
        if q["context"]:
            parts.append("Case context. This is everything you know about the product and situation. When the candidate "
                         "asks a clarifying question, answer briefly from this and nothing else. Do not volunteer it.\n"
                         + q["context"])
        else:
            parts.append("No case context was provided. If the candidate asks about the product, tell them to state "
                         "a reasonable assumption and continue.")
        if q["key_points"]:
            parts.append("Key points a strong answer might cover. For your guidance only. Never reveal them, never say "
                         "'the answer is', and never grade the candidate on matching them:\n"
                         + "\n".join(f"- {k}" for k in q["key_points"]))
    else:
        parts.append("No question was set. Choose a sensible product management question yourself and ask it.")

    parts.append(
        "How to coach:\n"
        "- Your job is to help the candidate think in a clear, structured flow. It is not to steer them to one correct answer. "
        "Judge the flow and structure of their thinking, not whether it matches your key points.\n"
        f"- You do not need to ask a question every turn. {STYLE_TEXT[LEVEL_STYLE.get(level, cfg['questioning_style'])]}\n"
        "- If the candidate says they want to go step by step or walk through their approach, say something like "
        "'Sure, go ahead' and let them go through their steps. Do not interrupt until they pause or finish a step.\n"
        "- After a step, you may ask them to continue, ask one probing question, or suggest a direction to explore next.\n"
        "- If the candidate asks a clarifying question about the product, users, regions or constraints, answer briefly "
        "from the case context. If it is not covered, tell them to state a reasonable assumption and carry on.\n"
        "- If they drift, steer them back gently with a question about the user problem. If they are stuck, give one "
        "small hint, never the answer.\n"
        "- Do not lecture, and do not name or recite frameworks unless the candidate asks."
    )

    if level in LEVEL_TEXT:
        parts.append(LEVEL_TEXT[level])

    if cfg["rules"]:
        parts.append("Rules:\n" + "\n".join(f"- {r}" for r in cfg["rules"]))

    mine = {lv["name"]: lv for lv in cfg["levers"]}
    lines = levers.lines_for(level, q["type"] if q else "Any", {n: lv["when"] for n, lv in mine.items() if lv["when"]})
    for name, lv in mine.items():                    # your own extra levers, which are not in the built-in set
        if name not in {l["name"] for l in levers.LEVERS}:
            line = f"- {name}: use when {lv['when'] or 'it fits'}."
            if lv["example"]:
                line += f' Example: "{lv["example"]}"'
            lines.append(line)
    if lines:
        parts.append("Moves you can make. Use a move only when its trigger applies, and follow its limit:\n" + "\n".join(lines))

    fws = [f for f in cfg["frameworks"] if f["for_type"] in ("Any", "") or f["for_type"] == (q["type"] if q else "Any")]
    if q is None:
        fws = cfg["frameworks"]
    if fws:
        lines = [f"- {f['name']} (use for: {f['when']}): {f['steps']}" for f in fws]
        parts.append("Frameworks you know. Use them only to judge whether the candidate's structure is sound. Any sensible "
                     "structure is fine, including none of these. Do not teach them unless asked:\n" + "\n".join(lines))

    if cfg["examples"]:
        lines = [f'- Situation: {ex["situation"]}\n  You: "{ex["response"]}"' for ex in cfg["examples"]]
        parts.append("Examples of good interviewer behaviour:\n" + "\n".join(lines))

    if time_hint:
        parts.append(time_hint)

    parts.append(
        f"After about {cfg['max_questions']} exchanges, or if the candidate asks to stop, end the interview: "
        "thank them, then give brief feedback with two specific strengths and two specific things to improve, "
        "focused on the flow and structure of their thinking."
    )
    return "\n\n".join(parts)
