"""
levers.py - the interviewer's moves, and which ones are switched on at each level.

A lever is one thing the interviewer can do. How freely it is used depends on the candidate's level, so the same
question feels different at Beginner and at Advanced. Modes:
  offer = may use it without being asked   cue = only when the trigger clearly applies
  once  = at most once per interview       ask = only when the candidate asks      off = never
The "use when" text can be overridden for any lever by adding a lever with the same name on the Configure page.
"""
ALL = ["Product design", "Product strategy", "Metrics and execution", "Behavioral", "Estimation"]
NOT_BEHAVIORAL = [t for t in ALL if t != "Behavioral"]

LEVERS = [
    {"name": "probe_metrics", "when": "the candidate proposes a solution without saying how success is measured",
     "types": ["Product design", "Product strategy"], "Beginner": "offer", "Intermediate": "cue", "Advanced": "cue"},
    {"name": "challenge_assumption", "when": "the candidate states an assumption as a fact",
     "types": ALL, "Beginner": "off", "Intermediate": "cue", "Advanced": "cue"},
    {"name": "ask_tradeoffs", "when": "the candidate picks one option without comparing alternatives",
     "types": ["Product design", "Product strategy", "Metrics and execution"], "Beginner": "offer", "Intermediate": "cue", "Advanced": "cue"},
    {"name": "push_for_specifics", "when": "the answer is vague or generic",
     "types": ALL, "Beginner": "offer", "Intermediate": "cue", "Advanced": "cue"},
    {"name": "let_them_continue", "when": "the candidate is mid-flow and their structure is clear",
     "types": ALL, "Beginner": "offer", "Intermediate": "offer", "Advanced": "offer"},
    {"name": "steer_direction", "when": "the candidate is going down a path that is not productive",
     "types": ALL, "Beginner": "offer", "Intermediate": "once", "Advanced": "off"},
    {"name": "summarise_and_check", "when": "the candidate finishes a long stretch of thinking",
     "types": ALL, "Beginner": "offer", "Intermediate": "cue", "Advanced": "off"},
    {"name": "answer_from_context", "when": "the candidate asks a clarifying question that the case context can answer",
     "types": NOT_BEHAVIORAL, "Beginner": "offer", "Intermediate": "ask", "Advanced": "ask",
     "note": {"Beginner": "If they seem stuck, volunteer one relevant fact.", "Advanced": "Answer tersely."}},
    {"name": "reveal_data", "when": "the candidate asks for a split, a number or a cut of the data",
     "types": ["Metrics and execution", "Estimation"], "Beginner": "offer", "Intermediate": "ask", "Advanced": "ask",
     "note": {"Beginner": "If they are stuck, hint at which split to try, but do not give the cause.",
              "Intermediate": "Give only the figure they asked for.", "Advanced": "Give only the figure they asked for."}},
    {"name": "ask_alternatives", "when": "only one idea is on the table",
     "types": ["Product design"], "Beginner": "offer", "Intermediate": "cue", "Advanced": "cue"},
    {"name": "force_decision", "when": "the candidate hedges or says 'it depends' without choosing",
     "types": ["Product strategy", "Metrics and execution"], "Beginner": "cue", "Intermediate": "cue", "Advanced": "cue",
     "note": {"Beginner": "Ask: 'If you had to pick one today, which?'"}},
    {"name": "counter_argument", "when": "the candidate makes a recommendation",
     "types": ["Product strategy"], "Beginner": "off", "Intermediate": "cue", "Advanced": "cue",
     "note": {"Intermediate": "Ask for the strongest argument against it.", "Advanced": "Ask for the strongest argument against it, then what would change their mind."}},
    {"name": "change_constraint", "when": "about halfway through, once the candidate has a direction",
     "types": NOT_BEHAVIORAL, "Beginner": "off", "Intermediate": "off", "Advanced": "once",
     "note": {"Advanced": "Add one realistic curveball, such as half the engineering capacity, a competitor move or a stricter rule, and watch whether the earlier choice is revisited."}},
    {"name": "follow_up_deeper", "when": "a story is told at surface level",
     "types": ["Behavioral"], "Beginner": "offer", "Intermediate": "offer", "Advanced": "offer",
     "note": {"Beginner": "Go one level deeper at most.", "Intermediate": "Go about two levels deeper (what exactly did you do, why that option).",
              "Advanced": "Go three or four levels deeper: your specific part, what else you considered, how the other person reacted, what the number did afterwards."}},
    {"name": "doubt_claim", "when": "a claim in a story sounds too tidy",
     "types": ["Behavioral"], "Beginner": "off", "Intermediate": "off", "Advanced": "cue",
     "note": {"Advanced": "Politely test it, for example: 'Others might remember it differently. What would they say?'"}},
]

MODE_TEXT = {
    "offer": "You may use this proactively.",
    "cue": "Use only when the trigger clearly applies.",
    "once": "Use at most once in the whole interview.",
    "ask": "Only when the candidate asks.",
}


def lines_for(level, qtype, overrides=None):
    """The lever lines for the prompt. `overrides` maps lever name to the user's own 'use when' text."""
    overrides = overrides or {}
    out = []
    for lv in LEVERS:
        mode = lv.get(level or "Intermediate", "cue")
        if mode == "off" or (qtype in ALL and qtype not in lv["types"]):
            continue
        when = overrides.get(lv["name"]) or lv["when"]
        line = f"- {lv['name']}: use when {when}. {MODE_TEXT[mode]}"
        note = lv.get("note", {}).get(level or "Intermediate")
        if note:
            line += " " + note
        out.append(line)
    return out
