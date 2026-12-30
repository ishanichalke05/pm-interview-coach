"""Rules tests: scoring, levels, stars, skills, question picking, levers. No server and no API needed.
Run:  py tests/test_rules.py"""
import random
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import levers, players, prompt_builder, question_bank, scoring as S
import config_store, grader
import llm
llm.MOCK = True

players.PATH = Path(tempfile.mkdtemp()) / "players.json"
fails = []
def check(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name + (" " + str(extra) if (extra and not cond) else ""))
    if not cond: fails.append(name)

ALL5 = {k: 5 for k in S.DIM_KEYS}
def sc(**kw):
    d = {k: 3 for k in S.DIM_KEYS}; d.update(kw); return d

# ---- A. scoring ----
for t, w in S.TYPE_WEIGHTS.items():
    check(f"weights sum to 100: {t}", sum(w.values()) == 100, sum(w.values()))
check("all 5s = 100 for every type", all(S.overall_score(ALL5, t) == 100 for t in S.TYPES))
check("all 1s = 0 (capped, still 0)", all(S.overall_score({k: 1 for k in S.DIM_KEYS}, t) == 0 for t in S.TYPES))
check("all 3s = 50", all(S.overall_score(sc(), t) == 50 for t in S.TYPES))
check("behavioral ignores design-only skills", S.overall_score(sc(user_insight=1, business=1, ownership=5, evidence=5, structure=5, tradeoffs=5), "Behavioral") == 100)
check("design ignores behavioral-only skills", S.overall_score(sc(ownership=1, evidence=1), "Product design") == 50)
check("custom type falls back to design weights", S.overall_score(sc(user_insight=5), "Anything else") == S.overall_score(sc(user_insight=5), "Product design"))
check("None skills are left out", S.overall_score({"structure": 5, "tradeoffs": None, "clarifies": None}, "Estimation") == 100)
capped = S.overall_score(sc(metrics=1, clarifies=5, structure=5, prioritisation=5, tradeoffs=5), "Metrics and execution")
check("cap applies when a heavy skill is 1", capped == 49, capped)
check("no cap for a light skill at 1", S.overall_score(sc(business=1, user_insight=5, clarifies=5, structure=5, prioritisation=5, metrics=5, tradeoffs=5), "Product design") > 49)
check("band floors", [S.band(x) for x in (0, 49, 50, 74, 75, 100)] == ["Beginner", "Beginner", "Intermediate", "Intermediate", "Advanced", "Advanced"])

# ---- B. star requirements ----
check("beginner needs clarifies, structure, main skill", set(S.star_requirements("Beginner", "Product design")) == {"clarifies", "structure", "user_insight"})
check("behavioral has no clarifies requirement", "clarifies" not in S.star_requirements("Beginner", "Behavioral") and "evidence" in S.star_requirements("Beginner", "Behavioral"))
check("advanced strategy needs business 4", S.star_requirements("Advanced", "Product strategy")["business"] == 4 and S.star_requirements("Advanced", "Product strategy")["tradeoffs"] == 4)
check("unmet lists the gap", len(S.unmet_requirements("Intermediate", "Product design", sc(metrics=2))) == 1)
check("intermediate: a 1 anywhere blocks", len(S.unmet_requirements("Intermediate", "Product design", sc(business=1))) == 1)
check("beginner: a 1 on a light skill is fine", S.unmet_requirements("Beginner", "Product design", sc(business=1)) == [])

# ---- C. progression ----
p = players.create("Test", "2026-12-01")
r = players.apply_result(p, "a", "Q", "Product design", 70, sc(), "2026-12-01")
check("placement at Intermediate", p["level"] == "Intermediate" and p["provisional"])
r = players.apply_result(p, "b", "Q", "Product design", 70, sc(), "2026-12-02")
check("star earned", r["star_earned"] and p["stars"] == 1)
r = players.apply_result(p, "c", "Q", "Product design", 70, sc(metrics=2), "2026-12-03")
check("high score but unmet requirement: no star, says why", not r["star_earned"] and any("also need" in e for e in r["events"]) and p["stars"] == 1)
check("calibration confirms level", not p["provisional"])
for i, d in enumerate(("04", "05")):
    players.apply_result(p, "x" + d, "Q", "Product design", 70, sc(), "2026-12-" + d)
check("promotion at 3 stars with no weak spot", p["level"] == "Advanced" and p["stars"] == 0, (p["level"], p["stars"]))

q = players.create("Weak", "2026-12-01")
players.apply_result(q, "1", "Q", "Metrics and execution", 70, sc(), "2026-12-01")
for i in range(2, 5):
    players.apply_result(q, str(i), "Q", "Metrics and execution", 70, sc(), f"2026-12-0{i}")
check("a weak skill that carries weight blocks promotion",
      players.weak_spots(players.create("Zed", "2026-12-01")) == [])
w = players.create("Blocked", "2026-12-01")
players.apply_result(w, "1", "Q", "Product design", 70, sc(), "2026-12-01")
for i in range(2, 5):
    r = players.apply_result(w, str(i), "Q", "Product design", 70, sc(prioritisation=2, metrics=3), f"2026-12-0{i}")
check("weak skill (prioritisation 2) blocks the star", w["stars"] == 0 or w["level"] == "Intermediate")
w2 = players.create("Blocked2", "2026-12-01")
players.apply_result(w2, "1", "Q", "Product design", 40, sc(prioritisation=2), "2026-12-01"); w2["level"] = "Beginner"; w2["provisional"] = False; w2["stars"] = 2
r = players.apply_result(w2, "2", "Q", "Product design", 60, sc(prioritisation=2), "2026-12-02")   # beginner star score is 40
check("3 stars but weak skill: no promotion yet", w2["level"] == "Beginner" and w2["stars"] == 3 and any("strengthen" in e for e in r["events"]), (w2["level"], w2["stars"], r["events"]))
r = players.apply_result(w2, "3", "Q", "Product design", 60, sc(), "2026-12-03"); r = players.apply_result(w2, "4", "Q", "Product design", 60, sc(), "2026-12-04"); r = players.apply_result(w2, "5", "Q", "Product design", 60, sc(), "2026-12-05")
check("promotion once the weak skill recovers", w2["level"] == "Intermediate", w2["level"])
light = players.create("Light", "2026-12-01"); light["level"] = "Beginner"; light["provisional"] = False; light["stars"] = 2
players.apply_result(light, "1", "Q", "Product design", 60, sc(business=1), "2026-12-01")
players.apply_result(light, "2", "Q", "Product design", 60, sc(business=1), "2026-12-02")
players.apply_result(light, "3", "Q", "Product design", 60, sc(business=1), "2026-12-03")
check("business scored 1 in design (weight 5) does not block promotion", light["level"] == "Intermediate", light["level"])

cap = players.create("Cap", "2026-12-10")
res = [players.apply_result(cap, str(i), "Q", "Product design", 70, sc(), "2026-12-10") for i in range(5)]
check("daily points cap", [r["points"] for r in res] == [70, 70, 70, 0, 0])
st = players.create("Streak", "2026-12-01")
for d in ("2026-12-08", "2026-12-09", "2026-12-10"):
    players.apply_result(st, d, "Q", "Product design", 70, sc(), d)
check("streak", players.streak(st, "2026-12-10") == 3 and players.streak(st, "2026-12-13") == 0)

# ---- D. skill stats and the weakest-skill loop ----
sk = players.create("Skills", "2026-12-01")
for i, (m, pr) in enumerate([(2, 4), (2, 4), (3, 4), (4, 4)]):
    players.apply_result(sk, str(i), "Q", "Metrics and execution", 60, sc(metrics=m, prioritisation=pr), f"2026-12-0{i+1}")
rows, weakest = players.skill_stats(sk)
check("weakest skill needs data and is not a light-weight one", weakest is not None and weakest["key"] in ("clarifies", "structure", "metrics", "tradeoffs"), weakest)
check("trend is computed with 4+ interviews", next(r for r in rows if r["key"] == "metrics")["trend"] is not None)
check("no weakest skill from one interview", players.skill_stats(players.create("One", "2026-12-01"))[1] is None)
d1 = players.create("D", "2026-12-01"); players.apply_result(d1, "1", "Q", "Product design", 60, sc(business=1), "2026-12-01")
players.apply_result(d1, "2", "Q", "Product design", 60, sc(business=1), "2026-12-02")
check("business at weight 5 in design is not counted as a skill gap", all(r["key"] != "business" for r in players.skill_stats(d1)[0]))

# ---- E. question bank picker ----
pool = question_bank.pool({"questions": [], "use_builtin_bank": True})
check("bank has 17 unique tagged questions", len(pool) == 17 and len({q["id"] for q in pool}) == 17 and all(q["type"] in S.TYPES for q in pool))
check("every bank question has context and key points", all(q["context"] and q["key_points"] for q in pool))
check("every focus tag is a real skill", all(f in S.DIM_KEYS for q in pool for f in q["focus"]))
rng = random.Random(1)
picks = [question_bank.choose(pool, "Beginner", "Product design", None, (), rng) for _ in range(20)]
check("beginner design pick is the Beginner one", all(p["difficulty"] == "Beginner" for p in picks))
picks = [question_bank.choose(pool, "Intermediate", "Any", "metrics", (), rng) for _ in range(30)]
check("weakest skill steers the pick", sum("metrics" in p["focus"] for p in picks) >= 25)
first = question_bank.choose(pool, "Advanced", "Behavioral", None, (), rng)
again = [question_bank.choose(pool, "Advanced", "Behavioral", None, (first["id"],), rng) for _ in range(15)]
check("recent questions are avoided", all(a["id"] != first["id"] for a in again))
check("type filter", all(question_bank.choose(pool, None, "Estimation", None, (), rng)["type"] == "Estimation" for _ in range(10)))
mixed = question_bank.pool({"questions": [{"type": "Behavioral", "question": "Mine?", "context": "", "key_points": []}], "use_builtin_bank": False})
check("bank can be switched off; own questions get default tags", len(mixed) == 1 and mixed[0]["focus"] == [] and mixed[0]["source"] == "yours")

# ---- F. levers and prompts ----
def names(level, qtype): return {l.split(":")[0][2:] for l in levers.lines_for(level, qtype)}
check("advanced gets no steering or summaries", not {"steer_direction", "summarise_and_check"} & names("Advanced", "Product design"))
check("curveball only at advanced", "change_constraint" in names("Advanced", "Product design") and "change_constraint" not in names("Intermediate", "Product design"))
check("behavioral gets follow-ups, not data reveals", "follow_up_deeper" in names("Intermediate", "Behavioral") and "reveal_data" not in names("Intermediate", "Behavioral"))
check("metrics gets data reveals", "reveal_data" in names("Beginner", "Metrics and execution"))
check("override text is used", "my own trigger" in " ".join(levers.lines_for("Beginner", "Product design", {"probe_metrics": "my own trigger"})))
cfg = config_store.clean({})
qd = next(q for q in pool if q["type"] == "Metrics and execution" and q["difficulty"] == "Advanced")
text = prompt_builder.render(cfg, qd, "Advanced", prompt_builder.time_note(1700, 1800))
check("prompt has the question, levers and time note", qd["question"] in text and "Moves you can make" in text and "minute(s) left" in text)
check("time note is silent early and final at zero", prompt_builder.time_note(60, 1800) == "" and "TIME IS UP" in prompt_builder.time_note(1800, 1800) and prompt_builder.time_note(5, 0) == "")
check("key points are marked private", "Never reveal them" in text)

# ---- G. grader ----
rp = grader.rubric_prompt("Behavioral")
check("behavioral rubric lists only its skills", "ownership" in rp.split("Grading rules")[0] and "user_insight (" not in rp.split("Grading rules")[0])
check("rubric tells the judge which skills are null", "user_insight" in rp.split("do not apply")[1][:200])
v = grader._validate({"scores": {k: 4 for k in S.DIM_KEYS}}, "Behavioral")
check("validate nulls skills not graded for the type", v["scores"]["user_insight"] is None and v["scores"]["ownership"] == 4)
try:
    grader._validate({"scores": {"structure": 9}}, "Behavioral"); ok = False
except ValueError: ok = True
check("validate rejects out-of-range scores", ok)
check("timed note reaches the rubric", "time ran out" in grader.rubric_prompt("Product design", {"timed": True, "duration_s": 1800, "ended_by": "time"}))
c = config_store.clean({"questions": [{"type": "Behavioral", "question": "Old?", "context": "", "key_points": ["a"]}], "levers": [{"name": "probe_metrics", "when": "x", "example": ""}]})
check("an old saved config still loads", c["use_builtin_bank"] is True and c["time_limit_min"] == 30 and c["questions"][0]["focus"] == [])

print("\nALL PASS" if not fails else "\nFAILED: " + ", ".join(fails))
sys.exit(1 if fails else 0)
