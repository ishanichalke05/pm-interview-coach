"""Browser test (needs playwright and a server running with --mock on port 5000). Saves screenshots to docs/img."""
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright

B = "http://127.0.0.1:5000"
OUT = Path(__file__).resolve().parent.parent / "docs" / "img"; OUT.mkdir(parents=True, exist_ok=True)
fails = []
def check(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name + (" " + str(extra) if (extra and not cond) else ""))
    if not cond: fails.append(name)

ANS = ["First I would clarify the goal and assume the user is a metro commuter.", "The main user pain is coordination, so I would prioritise the idea with most impact.",
       "My success metric is retention with a guardrail. The risk is complexity, a trade-off I would mitigate."]
def interview(pg, qtype=None, practice=False, url=B):
    pg.goto(url); pg.wait_for_function("document.getElementById('start').disabled === false")
    if qtype: pg.select_option("#qtype", qtype)
    pg.set_checked("#practice", practice)
    pg.click("#start"); pg.wait_for_selector(".msg.assistant", timeout=10000)
    for a in ANS:
        pg.fill("#input", a); pg.click("#send"); pg.wait_for_function("document.querySelectorAll('.msg').length >= " + str((ANS.index(a) + 1) * 2 + 1)); pg.wait_for_function("!document.getElementById('send').disabled")
    pg.click("#end"); pg.wait_for_selector("#result:not([hidden]) .scorehead", timeout=10000); pg.wait_for_timeout(1500)

with sync_playwright() as p:
    b = p.chromium.launch(); errs = []
    pg = b.new_page(viewport={"width": 430, "height": 900})
    pg.on("pageerror", lambda e: errs.append(str(e))); pg.on("console", lambda m: m.type == "error" and errs.append(m.text))

    pg.goto(B); pg.wait_for_selector("#welcome:not([hidden])")
    check("first visit asks for a name, start is disabled", pg.is_disabled("#start") and pg.is_hidden("#setup"))
    pg.fill("#newName", "Asha"); pg.click("#makeProfile"); pg.wait_for_selector("#welcome", state="hidden")
    check("profile badge appears after naming", "Asha" in pg.inner_text("#badge") and pg.is_visible("#setup") and pg.is_enabled("#start"))
    check("timed is on by default with 30 minutes", pg.is_checked("#timed") and pg.inner_text("#limitMin") == "30")

    pg.screenshot(path=str(OUT / "01-home.png"), clip={"x": 0, "y": 0, "width": 430, "height": 620})
    pg.click("#setup > .modes label.mode:nth-child(2)")
    pg.select_option("#qtype", "Behavioral"); pg.click("#start"); pg.wait_for_selector(".msg.assistant", timeout=10000)
    check("timer shows and counts", pg.is_visible("#timer") and pg.inner_text("#timer").startswith("29:") or pg.inner_text("#timer") == "30:00")
    check("meta line names the type", "Behavioral" in pg.inner_text("#meta"), pg.inner_text("#meta"))
    check("the start screen is replaced by the interview", pg.is_hidden("#setup") and pg.is_visible("#chat"))
    for a in ANS:
        pg.fill("#input", a); pg.click("#send"); pg.wait_for_function("!document.getElementById('send').disabled")
    pg.screenshot(path=str(OUT / "02-interview.png"))
    pg.click("#end"); pg.wait_for_selector("#result .scorehead", timeout=10000); pg.wait_for_timeout(1800)
    check("timer stops after ending", not pg.is_visible("#timer"))
    check("result shows only the 4 skills for behavioral", pg.locator("#result .dim").count() == 4, pg.locator("#result .dim").count())
    check("result includes the transcript", pg.locator("#result details.model").count() == 2)
    check("placement banner", "placed" in pg.inner_text("#result .levelup").lower())
    check("model answer is offered, collapsed", pg.locator("#result details.model").count() == 2 and not pg.locator("#result details.model").first.get_attribute("open"))
    pg.click("#result details.model summary >> nth=0"); pg.wait_for_timeout(300)
    check("model answer opens with an outline", pg.locator("#result details.model ol li").count() >= 3)
    pg.screenshot(path=str(OUT / "03-result.png"), full_page=True)
    check("skills panel is filled", pg.locator("#skills .skill").count() >= 1)
    check("recent interviews table has a row", pg.locator("#history table.hist tr").count() == 2)

    # second and third interviews: design and metrics, so the trend chart and a focus skill exist
    interview(pg, "Product design"); interview(pg, "Metrics and execution")
    check("a focus skill card appears after several interviews", pg.locator("#skills .focus").count() == 1, pg.inner_text("#skills")[:120])
    pg.screenshot(path=str(OUT / "04-skills.png"), clip={"x": 0, "y": 0, "width": 430, "height": 900})
    check("metrics result lists 5 skills", pg.locator("#result .dim").count() == 5)

    # practice interview
    interview(pg, "Estimation", practice=True)
    check("practice result is marked and keeps the level", "practice" in pg.inner_text("#result .bandname").lower() and "did not change" in pg.inner_text("#result .events"))

    # timer runs out -> auto end
    pg.goto(B + "/?limit=5"); pg.wait_for_function("document.getElementById('start').disabled === false")
    pg.click("#start"); pg.wait_for_selector(".msg.assistant", timeout=10000)
    for a in ANS:
        pg.fill("#input", a); pg.click("#send"); pg.wait_for_function("!document.getElementById('send').disabled")
    pg.wait_for_selector("#result .scorehead", timeout=15000)
    check("time up ends and grades the interview", pg.is_visible("#result .scorehead") and not pg.is_visible("#timer"))

    # history page
    hp = b.new_page(viewport={"width": 430, "height": 900}); hp.on("pageerror", lambda e: errs.append(str(e)))
    hp.goto(B + "/history"); hp.wait_for_selector("table.histlist tr.click")
    rows = hp.locator("table.histlist tr.click").count()
    check("history lists every interview", rows == 5, rows)
    check("trend chart is drawn", hp.locator("svg.trend polyline").count() == 1 and hp.locator("svg.trend circle").count() >= 3)
    check("practice rows are marked", "practice" in hp.inner_text("table.histlist"))
    hp.locator("table.histlist tr.click").nth(3).click(); hp.wait_for_selector("#detail:not([hidden]) .transcript .msg"); hp.wait_for_timeout(1200)
    check("detail shows transcript, bars and model answer", hp.locator("#detail .transcript .msg").count() >= 7 and hp.locator("#detail .dim").count() >= 4 and hp.locator("#detail details.model").count() == 1)
    hp.screenshot(path=str(OUT / "05-history.png"), full_page=True)

    # config page
    cp = b.new_page(viewport={"width": 900, "height": 900}); cp.on("pageerror", lambda e: errs.append(str(e))); cp.on("console", lambda m: m.type == "error" and errs.append(m.text))
    cp.goto(B + "/config"); cp.wait_for_selector("#bank table tr"); cp.wait_for_timeout(500)
    check("bank table lists 17 questions", cp.locator("#bank table tr").count() == 18, cp.locator("#bank table tr").count())
    check("built-in levers table lists 15", cp.locator("#builtin-levers table tr").count() == 16)
    check("preview picker includes bank questions", cp.locator("#preview-q option").count() == 17)
    cp.click("#add-question"); cp.wait_for_timeout(200)
    check("question cards have tag fields", cp.locator("#questions .card select[data-key=difficulty]").count() == 1 and cp.locator("#questions .card select[data-key=focus] option").count() == 9)
    card = cp.locator("#questions .card").first
    card.locator("[data-key=question]").fill("My own question?"); card.locator("select[data-key=difficulty]").select_option("Advanced")
    card.locator("select[data-key=focus]").select_option(["metrics", "tradeoffs"]); cp.fill("#time_limit_min", "20")
    cp.click("#save"); cp.wait_for_timeout(600); cp.reload(); cp.wait_for_selector("#questions .card"); cp.wait_for_timeout(500)
    check("tags and time limit survive save and reload", cp.input_value("#time_limit_min") == "20" and cp.locator("#questions .card select[data-key=difficulty]").first.input_value() == "Advanced"
          and sorted(cp.locator("#questions .card select[data-key=focus]").first.evaluate("e => [...e.selectedOptions].map(o => o.value)")) == ["metrics", "tradeoffs"])
    cp.select_option("#preview-q", index=3); cp.click("#preview"); cp.wait_for_selector("#prompt:not([hidden])")
    check("preview shows the question and the lever block", "Moves you can make" in cp.inner_text("#prompt"))
    cp.screenshot(path=str(OUT / "06-configure.png"), clip={"x": 0, "y": 0, "width": 900, "height": 1100})
    check("no console or page errors", not errs, errs)
    b.close()
print("\nALL PASS" if not fails else "\nFAILED: " + ", ".join(fails))
sys.exit(1 if fails else 0)
