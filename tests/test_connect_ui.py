"""Browser test of the 'Connect a model' card. Needs a server started WITHOUT mock and without keys:  python app.py
(The connect call is intercepted, so no real key or API is used.)  Run: py tests/test_connect_ui.py"""
import sys
from playwright.sync_api import sync_playwright
B = "http://127.0.0.1:5000"; fails = []
def check(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name + (" " + str(extra) if (extra and not cond) else ""))
    if not cond: fails.append(name)
state = {"ready": False, "saved": False}; posted = []
def status(route):
    route.fulfill(json={"mock": False, "key_set": state["ready"], "saved": state["saved"], "demo": False, "provider": "groq", "model": "llama-x",
                        "label": "Groq (hosts open-source models)", "providers": []})
def connect(route):
    import json
    body = json.loads(route.request.post_data); posted.append(body)
    if body["key"] == "bad-key-0000000000":
        route.fulfill(status=400, json={"error": "That did not work: API error 401. Check the key was copied completely."}); return
    state["ready"] = state["saved"] = True; route.fulfill(json={"ok": True, "label": "Groq", "model": "llama-x", "saved_in": "keyring"})
def forget(route): state["ready"] = state["saved"] = False; route.fulfill(json={"ok": True})
with sync_playwright() as p:
    b = p.chromium.launch(); pg = b.new_page(viewport={"width": 430, "height": 900}); errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.route("**/api/model_status", status); pg.route("**/api/connect", connect); pg.route("**/api/forget_key", forget)
    pg.goto(B); pg.wait_for_selector("#welcome:not([hidden])"); pg.fill("#newName", "Asha"); pg.click("#makeProfile"); pg.wait_for_selector("#connect:not([hidden])")
    check("without a key the Connect card shows and Start is disabled", pg.is_visible("#connect") and pg.is_disabled("#start") and pg.is_checked("#cremember"))
    check("the key box hides what you type", pg.get_attribute("#ckey", "type") == "password")
    pg.screenshot(path="docs/img/09-connect.png")
    pg.click("label.mode >> nth=1"); check("picking Claude changes the link to the Anthropic console", "anthropic" in pg.get_attribute("#clink", "href"))
    pg.click("label.mode >> nth=0")
    pg.fill("#ckey", "bad-key-0000000000"); pg.click("#cgo"); pg.wait_for_selector("#cmsg.error")
    check("a wrong key shows a clear error and stays on the card", "did not work" in pg.inner_text("#cmsg") and pg.is_visible("#connect") and pg.is_disabled("#start"))
    pg.fill("#ckey", "good-key-1234567890"); pg.click("#cgo"); pg.wait_for_selector("#connect", state="hidden")
    check("a good key hides the card, shows the model and enables Start", pg.is_visible("#modelline") and "Groq" in pg.inner_text("#mlabel") and pg.is_enabled("#start"))
    check("the key box is cleared and 'remember' was sent", pg.input_value("#ckey") == "" and posted[-1]["remember"] is True and posted[-1]["provider"] == "groq")
    check("a 'Forget my key' link is offered", pg.is_visible("#mforget"))
    pg.click("#mforget"); pg.wait_for_selector("#connect:not([hidden])")
    check("forgetting brings the card back", pg.is_disabled("#start"))
    check("no page errors", not errs, errs); b.close()
print("\nALL PASS" if not fails else "\nFAILED: " + ", ".join(fails)); sys.exit(1 if fails else 0)
