"""
players.py - player profiles and the progression rules (placement, stars, promotion).

A profile is saved in data/players.json. The only function that changes a player's level or stars is
apply_result(), so the whole game is one readable function you can test with made-up scores.
"""
import json
import re
from datetime import date, timedelta
from pathlib import Path

from scoring import (CALIBRATION_INTERVIEWS, CAP_SCORE, DAILY_POINT_CAP, DIM_KEYS, DIM_LABEL, LEVELS,
                     STAR_SCORE, STARS_TO_PROMOTE, TYPE_WEIGHTS, WEAK_SPOT_AVG, band, capped_by, type_of,
                     unmet_requirements)

PATH = Path(__file__).parent / "data" / "players.json"


# ---------- storage ----------
def _path():
    """The normal single-user file, or (public demo only) this visitor's own file."""
    import demo
    return demo.players_path() or PATH


def _load_all():
    path = _path()
    if path.exists():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, dict) and isinstance(data.get("players"), dict):
                return data
        except (OSError, json.JSONDecodeError):
            pass
    return {"players": {}}


def _save_all(data):
    path = _path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def clean_name(raw):
    name = re.sub(r"[^\w .'-]", "", str(raw or "")).strip()[:30]
    return name


def list_names():
    return sorted((p["name"] for p in _load_all()["players"].values()), key=str.lower)


def get(name):
    return _load_all()["players"].get(clean_name(name).lower())


def create(name, today):
    """Return the existing profile for this name, or make a new one."""
    name = clean_name(name)
    if not name:
        return None
    data = _load_all()
    key = name.lower()
    if key not in data["players"]:
        data["players"][key] = {"name": name, "created": today, "level": None, "stars": 0, "points": 0,
                                "provisional": True, "interviews": []}
        _save_all(data)
    return data["players"][key]


def save_profile(profile):
    data = _load_all()
    data["players"][profile["name"].lower()] = profile
    _save_all(data)


def current():
    """This app is for one person, so there is one profile: the one used most recently (or the only one)."""
    people = list(_load_all()["players"].values())
    if not people:
        return None
    def last_used(p):
        days = [i["date"] for i in p["interviews"]] + [i["date"] for i in p.get("practice", [])]
        return max(days) if days else p["created"]
    return max(people, key=last_used)


def level_of(name=None):
    p = get(name) if name else current()
    return p["level"] if p else None


def recent_question_ids(p, n=8):
    allrec = sorted(p["interviews"] + p.get("practice", []), key=lambda r: r.get("ts", r["date"]))
    return [r.get("question_id") for r in allrec[-n:] if r.get("question_id")]


def add_practice(p, record):
    p.setdefault("practice", []).append(record)


# ---------- progression rules ----------
def weak_spots(p):
    """Labels of skills whose average over the last 3 interviews is below the threshold."""
    last = p["interviews"][-3:]
    weak = []
    for key in DIM_KEYS:
        vals = [i["scores"][key] for i in last if i["scores"].get(key) is not None
                and TYPE_WEIGHTS[type_of(i.get("type"))].get(key, 0) >= 10]       # only skills that carry real weight
        if vals and sum(vals) / len(vals) < WEAK_SPOT_AVG:
            weak.append(DIM_LABEL[key])
    return weak


def streak(p, today):
    days = {i["date"] for i in p["interviews"]}
    if not days:
        return 0
    cur = date.fromisoformat(max(days))
    if (date.fromisoformat(today) - cur).days > 1:
        return 0
    count = 0
    while cur.isoformat() in days:
        count += 1
        cur -= timedelta(days=1)
    return count


def apply_result(p, interview_id, question, qtype, score, scores, today):
    """Update the profile for one graded interview. Returns what happened, for the results screen."""
    events = []
    level_before, stars_before = p["level"], p["stars"]
    star_earned = False

    if p["level"] is None:                                  # the first interview places you
        p["level"], p["stars"], p["provisional"] = band(score), 0, True
        events.append(f"Placed at {p['level']} level. It is provisional until you have done "
                      f"{CALIBRATION_INTERVIEWS} interviews.")
    elif score >= STAR_SCORE[p["level"]]:
        missed = unmet_requirements(p["level"], qtype, scores)
        if missed:
            events.append(f"Your score was high enough for a star, but at {p['level']} level you also need: "
                          + "; ".join(missed) + ".")
        elif p["stars"] < STARS_TO_PROMOTE:
            p["stars"] += 1
            star_earned = True
            events.append(f"Star earned ({p['stars']} of {STARS_TO_PROMOTE}).")
    else:
        events.append(f"No star this time. At {p['level']} level you need {STAR_SCORE[p['level']]} or more.")
    cap = capped_by(scores, qtype)
    if CAP_SCORE is not None and cap:
        events.append(f"Your score is capped at {CAP_SCORE} because one heavily weighted skill scored 1: " + ", ".join(cap) + ".")

    todays = sum(1 for i in p["interviews"] if i["date"] == today and i["points"] > 0)
    points = score if todays < DAILY_POINT_CAP else 0
    if points == 0:
        events.append(f"Daily points limit reached ({DAILY_POINT_CAP} interviews). This one still counts for your level.")
    p["points"] += points

    entry = {"id": interview_id, "date": today, "question": question, "type": qtype, "score": score,
             "scores": scores, "level_before": level_before, "level_after": None,
             "star_earned": star_earned, "points": points}
    p["interviews"].append(entry)

    if p["provisional"] and len(p["interviews"]) >= CALIBRATION_INTERVIEWS:     # confirm or adjust the placement
        avg = round(sum(i["score"] for i in p["interviews"][:CALIBRATION_INTERVIEWS]) / CALIBRATION_INTERVIEWS)
        p["provisional"] = False
        new_level = band(avg)
        if new_level != p["level"]:
            events.append(f"Calibration: your first {CALIBRATION_INTERVIEWS} interviews average {avg}, "
                          f"so your level is now {new_level}.")
            p["level"], p["stars"] = new_level, 0
        else:
            events.append(f"Calibration complete: your first {CALIBRATION_INTERVIEWS} interviews average {avg}, "
                          f"so {p['level']} is confirmed.")

    if p["stars"] >= STARS_TO_PROMOTE:                      # promotion needs the stars and no weak skill
        weak = weak_spots(p)
        if weak:
            events.append(f"You have all {STARS_TO_PROMOTE} stars, but to level up you also need to strengthen: "
                          + ", ".join(weak) + ".")
        elif p["level"] != LEVELS[-1]:
            nxt = LEVELS[LEVELS.index(p["level"]) + 1]
            p["level"], p["stars"] = nxt, 0
            events.append(f"Promoted to {nxt}! Your stars reset and the interviewer gets tougher.")
        else:
            events.append("Top level with all stars: you have mastered every level. Keep practising to stay sharp.")

    entry["level_after"] = p["level"]
    return {"events": events, "star_earned": star_earned, "points": points, "score": score,
            "level_before": level_before, "level_after": p["level"],
            "stars_before": stars_before, "stars_after": p["stars"]}


def skill_stats(p, window=6):
    """Per-skill average over your last scored interviews, with a trend, and the weakest skill."""
    rows = []
    for key in DIM_KEYS:
        # count a skill only from question types where it carries real weight (a design answer is not judged on business)
        vals = [i["scores"][key] for i in p["interviews"] if i["scores"].get(key) is not None
                and TYPE_WEIGHTS[type_of(i.get("type"))].get(key, 0) >= 10]
        if not vals:
            continue
        recent = vals[-window:]
        avg = sum(recent) / len(recent)
        trend = None
        if len(vals) >= 4:
            half = min(3, len(vals) // 2)
            trend = round(sum(vals[-half:]) / half - sum(vals[-2 * half:-half]) / half, 1)
        rows.append({"key": key, "label": DIM_LABEL[key], "avg": round(avg, 1), "n": len(vals), "trend": trend})
    rows.sort(key=lambda r: r["avg"])
    weakest = next((r for r in rows if r["n"] >= 2), None) if len(p["interviews"]) >= 2 else None
    return rows, weakest


def summary(p, today):
    """What the screen needs to show about a player."""
    n = len(p["interviews"])
    if p["level"] is None:
        goal = "Take your first interview to get placed at a level."
    elif p["provisional"]:
        goal = (f"{CALIBRATION_INTERVIEWS - n} more interview(s) to confirm your level. "
                f"A score of {STAR_SCORE[p['level']]}+ earns a star.")
    elif p["level"] == LEVELS[-1] and p["stars"] >= STARS_TO_PROMOTE:
        goal = "You are at the top level. Keep your scores high."
    elif p["level"] == LEVELS[-1]:
        goal = (f"{STARS_TO_PROMOTE - p['stars']} star(s) to master Advanced. "
                f"A score of {STAR_SCORE[p['level']]}+ earns a star.")
    else:
        nxt = LEVELS[LEVELS.index(p["level"]) + 1]
        goal = (f"{STARS_TO_PROMOTE - p['stars']} star(s) to reach {nxt}. "
                f"A score of {STAR_SCORE[p['level']]}+ earns a star, and no skill may average below {WEAK_SPOT_AVG}.")
    recent = [{"date": i["date"], "question": i["question"], "score": i["score"],
               "level_after": i["level_after"], "star_earned": i["star_earned"]}
              for i in reversed(p["interviews"][-8:])]
    skills, weakest = skill_stats(p)
    return {"exists": True, "skills": skills, "weakest": weakest, "scores": [i["score"] for i in p["interviews"]][-12:],
            "practice_count": len(p.get("practice", [])), "name": p["name"], "level": p["level"], "stars": p["stars"], "stars_needed": STARS_TO_PROMOTE,
            "points": p["points"], "provisional": p["provisional"], "interviews": n,
            "streak": streak(p, today), "goal": goal, "recent": recent}
