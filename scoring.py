"""
scoring.py - the rubric, the score maths and the level rules.

Every "game rule" is a named value here, so you can tune the game without touching anything else.
The rubric follows the assessment doc: nine skills, and each question type grades only the skills that matter for it
(a behavioral answer is never marked down for lacking a user segment). The numbers are a first guess: calibrate them
against interviews you grade by hand.
"""

LEVELS = ["Beginner", "Intermediate", "Advanced"]
TYPES = ["Product design", "Product strategy", "Metrics and execution", "Behavioral", "Estimation"]

BAND_FLOOR = {"Beginner": 0, "Intermediate": 50, "Advanced": 75}     # interview score needed to be placed in a band
STAR_SCORE = {"Beginner": 40, "Intermediate": 62, "Advanced": 82}    # interview score that earns a star at your level
STARS_TO_PROMOTE = 3
WEAK_SPOT_AVG = 2.5            # every skill must average at least this over your last 3 interviews to level up
CALIBRATION_INTERVIEWS = 3     # your level is provisional until you have done this many interviews
DAILY_POINT_CAP = 3            # only this many interviews a day add points, so grinding does not pay
TIME_LIMIT_MIN = 30            # default length of a timed interview

# One very weak skill can sink a real interview. If a skill that carries a lot of weight for this question type
# (CAP_WEIGHT or more) is scored 1, the total cannot exceed CAP_SCORE. Set CAP_SCORE to None to switch this off.
CAP_WEIGHT = 20
CAP_SCORE = 49

# Each skill is scored 1 to 5 by the judge. low/mid/high say what a 1, a 3 and a 5 look like in general;
# TYPE_NOTES below says what that means for each question type.
DIMENSIONS = [
    {"key": "clarifies", "label": "Clarifies and scopes",
     "low": "Assumes everything, or asks nothing useful",
     "mid": "Asks one or two useful questions or states an assumption, but misses key scope",
     "high": "States assumptions that narrow the scope without closing options, asks sharp questions, and adapts to the answers"},
    {"key": "structure", "label": "Structure and communication",
     "low": "Rambling or jumbled; the interviewer cannot tell where it is going",
     "mid": "A stated plan that is mostly followed; understandable but wordy or uneven",
     "high": "Lays out a plan, signposts, checks in between sections, is concise, and ends with a clear recommendation"},
    {"key": "user_insight", "label": "User and problem insight",
     "low": "One broad audience or demographic labels; needs listed as problems; jumps to solutions",
     "mid": "A few segments with a reason for the pick, and some real pain points",
     "high": "Segments built on motivation and behaviour, one chosen with reasons; separates needs from problems; picks one problem by severity and frequency"},
    {"key": "business", "label": "Business and market reasoning",
     "low": "Disconnected from how the company makes money; generic claims or a feature-by-feature competitor list",
     "mid": "Links options to revenue and cost; names real competitors and what they do",
     "high": "Uses the tension between stated goals and real behaviour to filter options; competitors' postures; says why now; a genuine point of view"},
    {"key": "prioritisation", "label": "Prioritisation and decisiveness",
     "low": "Lists many ideas or causes without choosing; an 'it depends' hedge",
     "mid": "Chooses something, with some reasons",
     "high": "Compares distinct options against clear criteria, chooses with reasons, and commits to a call"},
    {"key": "metrics", "label": "Metrics and data judgment",
     "low": "No success measure, or an obvious one with no alternative considered",
     "mid": "A metric tied to the goal; some hypotheses or numbers",
     "high": "Compares candidate metrics and says why the winner beats the next best; guardrails; names where the metric could mislead; sound numbers and sanity checks"},
    {"key": "tradeoffs", "label": "Trade-offs, risks and adaptability",
     "low": "No risks or downsides, or defends the answer unchanged under pushback",
     "mid": "Names a trade-off or risk and weighs it",
     "high": "Weighs trade-offs explicitly with stated assumptions, names risks and mitigations, and revises the answer when a new constraint arrives"},
    {"key": "ownership", "label": "Ownership, influence and learning",
     "low": "Says 'we' throughout, blames others, or wins by authority; a failure story with no lesson",
     "mid": "States their own actions and reaches agreement; names a lesson",
     "high": "Clear own decisions and reasons; brings people along without authority; owns mistakes and shows a changed approach"},
    {"key": "evidence", "label": "Evidence and depth",
     "low": "A vague or generic story, no result, or it collapses on follow-up",
     "mid": "A real situation with an outcome",
     "high": "A specific, recent story with stakes, a measurable result, and detail that holds up under follow-up questions"},
]
DIM_KEYS = [d["key"] for d in DIMENSIONS]
DIM_LABEL = {d["key"]: d["label"] for d in DIMENSIONS}
DIM_LABEL["communication"] = "Communication (older interviews)"       # key used before the nine-skill rubric

# Weights per question type. Each row adds up to 100. A skill that is missing from a type is not graded for it.
TYPE_WEIGHTS = {
    "Product design":        {"clarifies": 15, "structure": 15, "user_insight": 25, "business": 5,
                              "prioritisation": 15, "metrics": 10, "tradeoffs": 15},
    "Product strategy":      {"clarifies": 10, "structure": 15, "business": 30, "prioritisation": 20,
                              "metrics": 5, "tradeoffs": 20},
    "Metrics and execution": {"clarifies": 15, "structure": 10, "prioritisation": 15, "metrics": 40, "tradeoffs": 20},
    "Behavioral":            {"structure": 20, "tradeoffs": 20, "ownership": 30, "evidence": 30},
    "Estimation":            {"clarifies": 20, "structure": 25, "metrics": 45, "tradeoffs": 10},
}
MAIN_SKILL = {"Product design": "user_insight", "Product strategy": "business", "Metrics and execution": "metrics",
              "Behavioral": "evidence", "Estimation": "metrics"}

# What the judge should look for in each skill, for each type (short; drawn from the assessment doc).
TYPE_NOTES = {
    "Product design": {
        "clarifies": "States 2-4 assumptions (goal, user, platform) that narrow scope; adapts to what was learned.",
        "structure": "Gives a game plan, then checks in between sections; does not keep asking the interviewer what to do next.",
        "user_insight": "Segments by motivation and behaviour, picks one with reasons, walks through that user's actual day, separates needs from problems.",
        "business": "Ties the product to the company's goal and strategy.",
        "prioritisation": "Several distinct approaches (different mechanisms), judged on impact against effort, with a concrete v1.",
        "metrics": "A success metric plus a counter-metric.",
        "tradeoffs": "Names the main risk and a mitigation; revises the earlier choice when a new constraint arrives.",
    },
    "Product strategy": {
        "clarifies": "Pins down the scope: company, market, time horizon, and what success means.",
        "structure": "Each step builds on the last and the recommendation ties back to the analysis.",
        "business": "Links options to how the company makes money; names specific competitors, their posture and why now; says something the interviewer did not expect. A generic answer that could fit any company scores 1-2, and do not give 5 without a real point of view.",
        "prioritisation": "A specific call, not 'it depends'; names the strongest counter-argument unprompted and the signal that would change the decision.",
        "metrics": "Says how the bet would be judged and what would make them stop.",
        "tradeoffs": "Weighs ecosystem effects and conflicts (speed, quality, risk); adapts when a constraint forces a pivot.",
    },
    "Metrics and execution": {
        "clarifies": "Pins down the metric's definition, period, platform and segment, and checks for a data problem first.",
        "structure": "Signposts, summarises, and ends with a clear recommendation.",
        "prioritisation": "Orders hypotheses or actions by likelihood and cost, not by the order they came to mind.",
        "metrics": "Systematic investigation (product changes, bugs, rollouts, seasonality, external factors); compares candidate metrics and says where the chosen one could mislead; sensible guardrails; a test design with a threshold that would stop a rollout.",
        "tradeoffs": "Names the trade-off, weighs both sides, decides with stated assumptions and second-order effects.",
    },
    "Behavioral": {
        "structure": "Short set-up (about 20 percent), most of the time on the action and result.",
        "tradeoffs": "Judgment: what else was considered and why it was rejected; what they would do differently.",
        "ownership": "Uses 'I' for own actions; takes responsibility; influences without authority and keeps the relationship intact; owns a mistake and shows a changed approach. You cannot verify the story, so grade only what is shown.",
        "evidence": "A specific, recent situation with stakes and a measurable result (or a defensible estimate), and detail that survives follow-up questions. Stories that sound rehearsed or cannot answer follow-ups score 1-2.",
    },
    "Estimation": {
        "clarifies": "Pins down what is counted, where and over what period.",
        "structure": "Splits the number into a few parts that can each be guessed, and says why.",
        "metrics": "Explicit, reasonable assumptions; clean rounded arithmetic; compares the result with a known benchmark; says what the number means for a decision.",
        "tradeoffs": "Says which assumption matters most and how the answer would change.",
    },
}


def type_of(qtype):
    """Match a question's type to one in TYPE_WEIGHTS. Unknown or custom types are graded like product design."""
    return qtype if qtype in TYPE_WEIGHTS else "Product design"


def applicable(qtype):
    return TYPE_WEIGHTS[type_of(qtype)]


def overall_score(scores, qtype=None):
    """0 to 100 from the skill scores (1 to 5), using this question type's weights.
    A skill scored None, or not graded for this type, is left out. See CAP_SCORE for the weak-skill cap."""
    weights = applicable(qtype)
    items = [(w, scores.get(k)) for k, w in weights.items() if scores.get(k) is not None]
    total_weight = sum(w for w, _ in items)
    if not total_weight:
        return 0
    avg = sum(w * s for w, s in items) / total_weight          # 1.0 to 5.0
    score = round((avg - 1) / 4 * 100)
    if CAP_SCORE is not None and capped_by(scores, qtype):
        score = min(score, CAP_SCORE)
    return score


def capped_by(scores, qtype=None):
    """Labels of the heavy skills scored 1 (these cap the total)."""
    weights = applicable(qtype)
    return [DIM_LABEL[k] for k, w in weights.items() if w >= CAP_WEIGHT and scores.get(k) == 1]


def band(score):
    """Which level a score belongs to."""
    level = LEVELS[0]
    for name in LEVELS:
        if score >= BAND_FLOOR[name]:
            level = name
    return level


def star_requirements(level, qtype):
    """The minimum skill scores this level needs for a star, as {skill: minimum}. Only skills graded for the type."""
    weights = applicable(qtype)
    need = {}
    for k in ("clarifies", "structure", MAIN_SKILL[type_of(qtype)]):
        need[k] = 3
    if level in ("Intermediate", "Advanced"):
        for k in ("prioritisation", "metrics"):
            need[k] = 3
    if level == "Advanced":
        need["tradeoffs"] = 4
        if type_of(qtype) == "Product strategy":
            need["business"] = 4                                # a real point of view
    return {k: v for k, v in need.items() if k in weights}


def unmet_requirements(level, qtype, scores):
    """Which star requirements this interview missed, as readable strings. Empty means all met."""
    out = []
    weights = applicable(qtype)
    for k, minimum in star_requirements(level, qtype).items():
        s = scores.get(k)
        if s is not None and s < minimum:
            out.append(f"{DIM_LABEL[k]} at {minimum}+ (you scored {s})")
    if level in ("Intermediate", "Advanced"):                   # no skill below 2 from Intermediate up
        for k in weights:
            s = scores.get(k)
            if s is not None and s < 2 and k not in star_requirements(level, qtype):
                out.append(f"{DIM_LABEL[k]} at 2+ (you scored {s})")
    return out
