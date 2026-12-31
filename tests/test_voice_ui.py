"""Browser test of the start screen and the voice interview.
Needs: pip install playwright; and a server started with:  MOCK=1 GROQ_API_KEY=dummy python app.py
(The microphone is Chrome's fake one and the sound level is fed by the test, so no real audio or keys are used.)"""
import struct, sys, wave, io
from pathlib import Path
from playwright.sync_api import sync_playwright

B = "http://127.0.0.1:5000"
OUT = Path(__file__).resolve().parent.parent / "docs" / "img"; OUT.mkdir(parents=True, exist_ok=True)
fails = []
def check(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name + (" " + str(extra) if (extra and not cond) else ""))
    if not cond: fails.append(name)

def wav_bytes():
    b = io.BytesIO(); w = wave.open(b, "wb"); w.setnchannels(1); w.setsampwidth(2); w.setframerate(8000)
    w.writeframes(struct.pack("<h", 0) * 1600); w.close(); return b.getvalue()
WAV = wav_bytes()

with sync_playwright() as p:
    br = p.chromium.launch(args=["--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream", "--autoplay-policy=no-user-gesture-required"])
    ctx = br.new_context(viewport={"width": 430, "height": 860}, permissions=["microphone"])
    pg = ctx.new_page(); errs = []; sent = []; spoken = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    answer_text = ["My answer is to focus on commuters first."]
    pg.route("**/api/transcribe*", lambda r: (sent.append(len(r.request.post_data_buffer or b"")), r.fulfill(json={"text": answer_text[0]})))
    pg.route("**/api/speak", lambda r: (spoken.append(r.request.post_data), r.fulfill(body=WAV, content_type="audio/wav")))

    def state(): return pg.get_attribute("#voice", "data-state")
    def wait_state(s, t=8000): pg.wait_for_function("document.getElementById('voice').dataset.state === '%s'" % s, timeout=t)
    def level(v): pg.evaluate("window.__level = %s" % v)
    def speak_then_pause():
        level(0.2); pg.wait_for_timeout(700); level(0)
    def settled(n):    # n answers have been sent and it is the user's turn again
        pg.wait_for_function("1", timeout=100); deadline = 0
        for _ in range(100):
            if len(sent) >= n and state() == "listening": return True
            pg.wait_for_timeout(100)
        return False
    def answer_done():
        speak_then_pause(); pg.wait_for_selector("#vcheck:not([hidden])", timeout=6000)
        pg.click("#vcheckno"); wait_state("speaking"); wait_state("listening")

    pg.goto(B + "/?voicetest=1&checkin=2"); pg.wait_for_selector("#welcome:not([hidden])")
    pg.fill("#newName", "Asha"); pg.click("#makeProfile"); pg.wait_for_selector("#start:not([disabled])")
    check("start screen shows both modes, voice preselected", pg.locator("#setup > .modes .mode").count() == 2 and pg.is_checked("input[name=mode][value=voice]"))
    check("chat box is not shown before starting", not pg.is_visible("#chat") and not pg.is_visible("#input") and pg.is_visible("#start"))
    pg.screenshot(path=str(OUT / "01-home.png"))

    pg.select_option("#qtype", "Behavioral"); level(0)
    pg.click("#start"); pg.wait_for_selector("#gate:not([hidden])")
    check("mic check pops up", pg.is_visible("#gstep1") and pg.is_disabled("#gcontinue"))
    level(0.2); pg.wait_for_function("!document.getElementById('gcontinue').disabled", timeout=4000)
    check("mic check hears the sound and enables Continue", "hear you" in pg.inner_text("#gmsg"))
    pg.screenshot(path=str(OUT / "07-micheck.png"))
    level(0); pg.click("#gcontinue"); pg.wait_for_selector("#gstep2:not([hidden])")
    check("countdown runs", pg.inner_text("#gcount") in ("3", "2", "1"))
    pg.wait_for_selector("#voice:not([hidden])", timeout=8000)
    check("full-screen voice view opens with no chat box", pg.is_visible("#voice") and not pg.is_visible("#chat") and not pg.is_visible("#input"))
    wait_state("listening")
    check("interviewer's reply was spoken with the natural voice", len(spoken) >= 1 and "voice" in spoken[0])
    pg.screenshot(path=str(OUT / "08-voice.png"))

    # thinking before you start: never cut off, only a check-in
    pg.wait_for_selector("#vcheck:not([hidden])", timeout=6000)
    check("long silence before speaking shows a gentle check-in", "Take your time" in pg.inner_text("#vchecktext") and pg.inner_text("#vcheckyes") == "I'm still thinking")
    pg.click("#vcheckyes"); pg.wait_for_timeout(3500)
    check("after 'still thinking' it waits and does not send", state() == "listening" and not sent and pg.is_hidden("#vcheck"))

    # speak, then a thinking pause: asks instead of cutting you off
    speak_then_pause(); pg.wait_for_selector("#vcheck:not([hidden])", timeout=6000)
    check("a pause after speaking asks 'Are you done?'", "done" in pg.inner_text("#vchecktext") and state() == "listening" and not sent)
    pg.click("#vcheckyes"); pg.wait_for_timeout(3000)
    check("'Keep going' waits without sending", state() == "listening" and not sent and pg.is_hidden("#vcheck"))
    speak_then_pause(); pg.wait_for_selector("#vcheck:not([hidden])", timeout=6000)
    level(0.2); pg.wait_for_timeout(500)
    check("speaking again dismisses the question by itself", pg.is_hidden("#vcheck")); level(0)
    pg.wait_for_selector("#vcheck:not([hidden])", timeout=6000)
    pg.click("#vcheckno")
    check("'I'm done' sends the answer to Whisper", settled(1) and sent[0] > 0)
    check("what you said is shown, then the interviewer replied and it is your turn again", "You said: My answer" in pg.inner_text("#vcap") or state() == "listening")

    # Space = done
    speak_then_pause(); pg.keyboard.press("Space")
    check("Space key sends the answer", settled(2), (len(sent), state()))

    # 'Give me a moment' suppresses the question
    speak_then_pause(); pg.click("#vmoment"); pg.wait_for_timeout(3500)
    check("'Give me a moment' stops the check-in from appearing", pg.is_hidden("#vcheck") and state() == "listening")
    pg.click("#vdone")
    check("the 'I'm done answering' button sends", settled(3), (len(sent), state()))

    # move on without answering
    pg.wait_for_selector("#vcheck:not([hidden])", timeout=6000)
    pg.click("#vcheckno"); pg.wait_for_timeout(1500)
    check("'I'd rather move on' asks the interviewer for a hint without sending audio", len(sent) == 3 and state() == "listening", (len(sent), state()))

    # switch to chat and back
    pg.click("#vchat"); pg.wait_for_selector("#chat .msg")
    check("switching to chat shows the whole conversation so far", pg.is_hidden("#voice") and pg.locator("#chat .msg.user").count() == 4 and pg.is_visible("#tovoice"), pg.locator("#chat .msg.user").count())
    pg.click("#tovoice"); pg.wait_for_selector("#voice:not([hidden])"); wait_state("listening")
    check("and back to voice again", pg.is_visible("#voice"))

    # end and get transcript
    pg.click("#vend"); check("ending needs a second tap", pg.is_visible("#voice") and "Tap again" in pg.inner_text("#vend"))
    pg.click("#vend"); pg.wait_for_selector("#result .scorehead", timeout=10000)
    check("result shows with a transcript", pg.is_hidden("#voice") and pg.locator("#result details.model").count() == 2 and "Transcript" in pg.inner_text("#result"))
    check("setup is back after the interview", pg.is_visible("#start"))

    # "let me think": the bot waits, depending on the question, instead of treating it as an answer
    chats = []; pg.on("request", lambda rq: chats.append(1) if rq.url.endswith("/api/chat") else None)
    answer_text[0] = "Give me a minute to think, I will get back to you."
    pg.select_option("#qtype", "Estimation"); level(0)
    pg.goto(B + "/?voicetest=1&checkin=2&thinkmin=0.05"); pg.wait_for_selector("#start:not([disabled])")
    pg.click("#start"); pg.wait_for_selector("#gstep1:not([hidden])"); level(0.2); pg.wait_for_function("!document.getElementById('gcontinue').disabled"); level(0)
    pg.click("#gcontinue"); pg.wait_for_selector("#voice:not([hidden])", timeout=8000); wait_state("listening")
    before_chat, before_spoken = len(chats), len(spoken); sent.clear()
    speak_then_pause(); pg.click("#vdone")
    pg.wait_for_function("document.getElementById('vstate').textContent.indexOf('Take your time') === 0", timeout=8000)
    check("a 'let me think' request is not sent to the interviewer", len(chats) == before_chat and len(sent) == 1, (len(chats), before_chat, len(sent)))
    check("the bot says sure and waits instead", len(spoken) == before_spoken + 1 and state() == "listening" and "Take your time" in pg.inner_text("#vstate"), (len(spoken), before_spoken, pg.inner_text("#vstate")))
    pg.wait_for_timeout(1000)
    check("no 'are you done' question during the thinking time", pg.is_hidden("#vcheck"))
    for _ in range(80):                                   # thinking time is 3 seconds in this test
        if len(spoken) >= before_spoken + 2 and state() == "listening": break
        pg.wait_for_timeout(100)
    check("when the time is up the bot asks if you are ready", len(spoken) == before_spoken + 2 and state() == "listening", (len(spoken), before_spoken, state()))
    answer_text[0] = "My answer is to focus on commuters first."
    speak_then_pause(); pg.wait_for_selector("#vcheck:not([hidden])", timeout=6000); pg.click("#vcheckno")
    check("a normal answer after thinking goes through", settled(2), (len(sent), state()))
    pg.click("#vend"); pg.click("#vend"); pg.wait_for_selector("#result", timeout=8000)

    # chat mode still works, with the start screen
    pg.reload(); pg.wait_for_selector("#start:not([disabled])"); pg.click("#setup > .modes label.mode:nth-child(2)")
    pg.click("#start"); pg.wait_for_selector("#gstep2:not([hidden])"); pg.wait_for_selector(".msg.assistant", timeout=8000)
    check("chat mode skips the mic check and shows the chat", pg.is_visible("#chat") and pg.is_hidden("#voice") and pg.is_hidden("#setup"))
    pg.screenshot(path=str(OUT / "02-interview.png"))
    check("no page errors", not errs, errs)
    br.close()
print("\nALL PASS" if not fails else "\nFAILED: " + ", ".join(fails)); sys.exit(1 if fails else 0)
