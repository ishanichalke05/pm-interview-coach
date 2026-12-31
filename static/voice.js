// voice.js - the voice interview. Full-screen "call" with an orb, no chat bubbles.
// The page (index.html) supplies hooks: Voice.hooks = { submit(text) -> {ok, reply|error}, toChat(), end(), score() }.
// Listening: records your answer and sends it to Whisper (if the server has a Groq key), else uses the browser's recognition.
// Speaking: natural server voice (edge-tts) if available, else the browser's built-in voice.
// Thinking pauses never end your turn on their own: see "Ask me" mode below.
const Voice = (() => {
  const params = new URLSearchParams(location.search);
  const TEST = params.get("voicetest") === "1";            // tests can feed microphone levels through window.__level
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  const g = (id) => document.getElementById(id);
  let caps = { stt: "browser", tts: "browser", voices: [] };
  let stream = null, ctx = null, analyser = null, buf = null;
  let open = false, state = "idle", token = 0;            // token changes whenever we cancel, so old loops stop
  let lastReply = "", audioEl = null, loopTimer = null, ttsBroken = false;
  let hooks = {};
  let floor = 0.008;                                        // the room's background noise level, tracked across the whole interview

  // ---------- settings ----------
  const cfg = () => ({
    checkin: Number(params.get("checkin")) || 10,                                    // seconds of quiet before we ask if you are done
    thinkScale: params.get("thinkmin") ? Number(params.get("thinkmin")) : 0,         // tests only: overrides the thinking-time length (minutes)
    lang: g("lang") ? g("lang").value : "en-IN",
    voice: g("vvoice") ? g("vvoice").value : "",
  });

  async function init() {
    try { caps = await (await fetch("/api/voice_caps")).json(); } catch (e) { /* keep the browser defaults */ }
    const sel = g("vvoice");
    if (sel) {
      sel.innerHTML = "";
      sel.append(new Option("Automatic", ""));
      (caps.voices || []).forEach((v) => sel.append(new Option(v.label, v.id)));
      sel.disabled = caps.tts !== "edge";
      const saved = localStorage.getItem("coach_vvoice"); if (saved && [...sel.options].some((o) => o.value === saved)) sel.value = saved;
    }
    return caps;
  }
  const serverSTT = () => caps.stt === "whisper" || caps.stt === "local";
  const supported = () => !!(navigator.mediaDevices && navigator.mediaDevices.getUserMedia) && (serverSTT() ? typeof MediaRecorder !== "undefined" : !!SR);

  // ---------- microphone ----------
  async function openMic() {
    if (stream && stream.active) return stream;
    stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true } });
    ctx = new (window.AudioContext || window.webkitAudioContext)();
    const src = ctx.createMediaStreamSource(stream);
    analyser = ctx.createAnalyser(); analyser.fftSize = 1024; src.connect(analyser);
    buf = new Float32Array(analyser.fftSize);
    return stream;
  }
  function releaseMic() {
    if (stream) stream.getTracks().forEach((t) => t.stop());
    if (ctx) { try { ctx.close(); } catch (e) { /* already closed */ } }
    stream = ctx = analyser = null; floor = 0.008;
  }
  function level() {
    if (TEST && window.__level !== undefined) return Number(window.__level);
    if (!analyser) return 0;
    analyser.getFloatTimeDomainData(buf);
    let sum = 0; for (let i = 0; i < buf.length; i++) sum += buf[i] * buf[i];
    return Math.sqrt(sum / buf.length);
  }

  // ---------- screen ----------
  function ui(next, label, caption) {
    state = next;
    const box = g("voice");
    box.dataset.state = next;
    if (label !== undefined) g("vstate").textContent = label;
    if (caption !== undefined) g("vcap").textContent = caption;
    g("vskip").hidden = next !== "speaking";
    g("vdone").hidden = next !== "listening";
    g("vmoment").hidden = next !== "listening";
    g("vrepeat").hidden = !(next === "listening" || next === "error");
    if (next !== "listening") { g("vcheck").hidden = true; setRing(0); box.style.setProperty("--lvl", 0); }
  }
  function setRing(frac) {
    const c = g("vringfg"); const len = 2 * Math.PI * 92;
    c.style.strokeDasharray = len; c.style.strokeDashoffset = len * (1 - Math.max(0, Math.min(1, frac)));
  }
  function showCheck(kind) {          // kind: "start" (nothing said yet) or "after" (you have spoken)
    const box = g("vcheck"); box.hidden = false; box.dataset.kind = kind;
    g("vchecktext").textContent = kind === "start" ? "Take your time. Still thinking?" : "Are you done with your answer?";
    g("vcheckyes").textContent = kind === "start" ? "I'm still thinking" : "Keep going";
    g("vcheckno").textContent = kind === "start" ? "I'd rather move on" : "I'm done";
  }

  // ---------- the interviewer speaks ----------
  function cancelSpeech() {
    if (audioEl) { try { audioEl.pause(); } catch (e) { /* ignore */ } audioEl = null; }
    if (window.speechSynthesis) window.speechSynthesis.cancel();
  }
  function splitText(text, max) {
    const sentences = text.replace(/\s+/g, " ").match(/[^.!?]+[.!?]*\s*/g) || [text];
    const out = []; let cur = "";
    for (const s of sentences) { if ((cur + s).length > max && cur) { out.push(cur.trim()); cur = ""; } cur += s; }
    if (cur.trim()) out.push(cur.trim());
    return out;
  }
  function playBlob(blob, myToken) {
    return new Promise((resolve, reject) => {
      const url = URL.createObjectURL(blob);
      const a = new Audio(url); audioEl = a;
      const done = () => { URL.revokeObjectURL(url); resolve(); };
      a.onended = done; a.onerror = () => { URL.revokeObjectURL(url); reject(new Error("audio")); };
      a.play().catch((e) => { URL.revokeObjectURL(url); reject(e); });
    });
  }
  async function speakEdge(text, myToken) {
    const c = cfg();
    const fetches = splitText(text, 200).map((t) => fetch("/api/speak", { method: "POST", headers: { "content-type": "application/json" },
      body: JSON.stringify({ text: t, voice: c.voice, lang: c.lang }) }).then((r) => { if (!r.ok) throw new Error("speak " + r.status); return r.blob(); }));
    fetches.forEach((p) => p.catch(() => {}));
    for (const p of fetches) { const blob = await p; if (myToken !== token) return; await playBlob(blob, myToken); if (myToken !== token) return; }
  }
  function speakBrowser(text, myToken) {
    return new Promise((resolve) => {
      const synth = window.speechSynthesis;
      if (!synth || !g("speakReplies").checked) { resolve(); return; }
      synth.cancel();
      const u = new SpeechSynthesisUtterance(text); u.lang = cfg().lang;
      const vs = synth.getVoices(); const base = u.lang.slice(0, 2).toLowerCase();
      u.voice = vs.find((v) => v.lang.replace("_", "-").toLowerCase() === u.lang.toLowerCase()) || vs.find((v) => v.lang.toLowerCase().startsWith(base)) || null;
      u.onend = u.onerror = () => resolve();
      synth.speak(u);
    });
  }
  async function say(text, keepLast) {
    const my = token; if (!keepLast) lastReply = text;
    ui("speaking", g("vwho").textContent + " is speaking", "");
    if (caps.tts === "edge" && !ttsBroken && g("speakReplies").checked) {
      try { await speakEdge(text, my); return; }
      catch (e) { if (my !== token) return; ttsBroken = true; cancelSpeech(); }      // fall back to the browser voice from now on
    }
    if (my === token) await speakBrowser(text, my);
  }

  // ---------- "let me think" ----------
  const THINK = /\b(let me think|give me (a |some |just a )?(moment|minute|second|sec|time|bit)|need (a |some )?(moment|minute|second|time)|take (a |some )?(moment|minute|second|time)|get back to you|bear with me|hold on|one (moment|second|minute)|just a (sec|second|moment|minute)|(i will|i'll|will|let me) think)\b/i;
  function looksLikeThinkRequest(text) {
    const words = text.trim().split(/\s+/).length;
    return words <= 16 && THINK.test(text);              // short, so a real answer that happens to say "let me think" is not caught
  }

  // ---------- you speak ----------
  async function transcribe(blob) {
    const r = await fetch("/api/transcribe?lang=" + encodeURIComponent(cfg().lang), { method: "POST", headers: { "content-type": blob.type || "audio/webm" }, body: blob });
    const data = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(data.error || "Could not transcribe");
    return data.text || "";
  }

  async function listen(note, thinkMs) {
    const my = ++token;
    ui("listening", "Your turn. Speak whenever you are ready.", note || "");
    try { await openMic(); } catch (e) { ui("error", "The microphone is blocked", "Allow it in the address bar, or switch to chat."); showRetry(() => listen()); return; }
    const c = cfg();
    const whisper = serverSTT();
    let recorder = null, chunks = [], sr = null, srFinal = "", srInterim = "";
    if (whisper) {
      const mimes = ["audio/webm;codecs=opus", "audio/webm", "audio/mp4", "audio/ogg"];
      const mime = mimes.find((m) => window.MediaRecorder && MediaRecorder.isTypeSupported && MediaRecorder.isTypeSupported(m)) || "";
      recorder = mime ? new MediaRecorder(stream, { mimeType: mime }) : new MediaRecorder(stream);
      recorder.ondataavailable = (e) => { if (e.data && e.data.size) chunks.push(e.data); };
      recorder.start(250);
    } else if (SR) {
      sr = new SR(); sr.lang = c.lang; sr.continuous = true; sr.interimResults = true;
      sr.onresult = (e) => { srInterim = ""; for (let i = e.resultIndex; i < e.results.length; i++) { const t = e.results[i][0].transcript; if (e.results[i].isFinal) srFinal += t + " "; else srInterim += t; } };
      sr.onend = () => { if (my === token && state === "listening") { try { sr.start(); } catch (err) { /* ignore */ } } };
      try { sr.start(); } catch (err) { /* ignore */ }
    }

    // Voice activity: what counts as "talking" is learnt from the room's own noise level.
    const t0 = Date.now(); let voicedMs = 0, spoke = false, lastVoice = t0, holdUntil = 0;
    let asked = false, waitingForYou = false, lastTick = t0, thinkUntil = thinkMs ? t0 + thinkMs : 0;
    if (thinkMs) g("vstate").textContent = "Take your time. I am waiting.";
    let timer = null;
    const done = (why) => { clearInterval(timer); if (loopTimer === timer) loopTimer = null; finish(why); };
    const releaseHooks = () => { g("vdone").onclick = g("vmoment").onclick = g("vcheckyes").onclick = g("vcheckno").onclick = null; };

    async function finish(why) {
      releaseHooks();
      if (my !== token) return;
      let text = "";
      ui("thinking", "Thinking...", "");
      try {
        if (whisper) {
          const stopped = new Promise((res) => { recorder.onstop = res; });
          try { recorder.stop(); } catch (e) { /* already stopped */ }
          await stopped;
          if (my !== token) return;
          if (why === "move-on" || why === "think-ended" || !spoke) text = "";
          else text = await transcribe(new Blob(chunks, { type: recorder.mimeType || "audio/webm" }));
        } else if (sr) {
          sr.onend = null; try { sr.stop(); } catch (e) { /* ignore */ }
          await new Promise((res) => setTimeout(res, 700));
          text = (srFinal + srInterim).trim();
        }
      } catch (e) {
        if (my !== token) return;
        ui("error", "I could not hear that clearly", e.message);
        showRetry(() => listen());
        return;
      }
      if (my !== token) return;
      if (why === "think-ended") {
        ui("speaking", g("vwho").textContent + " is speaking", "");
        await say("Your thinking time is up. Are you ready to share your thoughts?", true);
        if (my === token) listen();
        return;
      }
      if (why === "move-on") text = "I am not sure how to approach this. Could you give me a small hint, or move on to the next part?";
      if (!text) { listen("I did not catch that. Please say it again."); return; }
      g("vcap").textContent = "You said: " + text;
      if (hooks.thinkMinutes && looksLikeThinkRequest(text)) {              // not an answer: give them time, do not send it to the interviewer
        const mins = cfg().thinkScale || hooks.thinkMinutes();
        const label = mins >= 1 ? (mins === 1 ? "a minute" : Math.round(mins) + " minutes") : "a little while";
        await say("Sure, take your time. I will wait about " + label + ", and then check in.", true);
        if (my === token) listen("Thinking time: about " + label + ". Start speaking whenever you are ready.", mins * 60000);
        return;
      }
      const res = await hooks.submit(text);
      if (my !== token) return;
      if (!res.ok) { ui("error", "Something went wrong", res.error); showRetry(async () => { const again = await hooks.submit(text); if (again.ok) { await after(again.reply); } else { ui("error", "Something went wrong", again.error); } }, true); return; }
      await after(res.reply);
    }

    g("vdone").onclick = () => done("done");
    g("vmoment").onclick = () => { holdUntil = Date.now() + 60000; g("vcheck").hidden = true; asked = false; setRing(0); g("vcap").textContent = "Take your time. I will wait about a minute without asking."; };
    g("vcheckyes").onclick = () => { g("vcheck").hidden = true; waitingForYou = true; asked = false; lastVoice = Date.now(); setRing(0); g("vcap").textContent = "Okay, I am waiting for you."; };
    g("vcheckno").onclick = () => done(g("vcheck").dataset.kind === "start" ? "move-on" : "done");

    timer = loopTimer = setInterval(() => {
      if (my !== token) { clearInterval(timer); return; }
      const now = Date.now(); const l = level();
      // Background noise = the quietest recent level: it drops at once, and creeps up only slowly, so speech is never learnt as noise.
      floor = l < floor ? l : Math.min(0.05, floor + (l - floor) * 0.001);
      const thr = Math.max(0.02, floor * 3);
      g("voice").style.setProperty("--lvl", Math.min(1, l * 9).toFixed(2));
      if (l > thr) {
        voicedMs += now - lastTick; lastVoice = now;
        if (!spoke && voicedMs >= 300) { spoke = true; thinkUntil = 0; setRing(0); }     // you started talking: thinking time is over
        if (spoke) { g("vcheck").hidden = true; asked = false; waitingForYou = false; setRing(0); }
      }
      lastTick = now;
      if (now - t0 > 180000) { done("long"); return; }                      // 3 minutes is the longest single answer
      const quiet = (now - lastVoice) / 1000;
      if (thinkUntil) {                                                     // you asked for time to think
        if (now < thinkUntil) { setRing((now - t0) / thinkMs); return; }
        thinkUntil = 0; done("think-ended"); return;
      }
      if (now < holdUntil) return;                                          // "Give me a moment"
      if (!spoke) {                                                         // you have not started yet: never cut you off
        if (!waitingForYou && !asked && (now - t0) / 1000 >= c.checkin + 0.45) { asked = true; showCheck("start"); }
        return;
      }
      if (!waitingForYou && !asked) {                                       // a long pause is only a question, never the end of your turn
        setRing(quiet / c.checkin);
        if (quiet >= c.checkin) { asked = true; showCheck("after"); }
      }
    }, 50);
    if (TEST) window.__voiceDone = (why) => done(why || "done");
  }

  async function after(reply) {
    const my = token;
    if (!open) return;
    await say(reply);
    if (my !== token || !open) return;
    g("vfinal").hidden = !(hooks.isLast && hooks.isLast());     // the interviewer has wrapped up: offer the score
    listen();
  }

  function showRetry(fn, resend) {
    const b = g("vretry"); b.hidden = false; b.textContent = resend ? "Try again" : "Listen again";
    b.onclick = () => { b.hidden = true; fn(); };
  }

  // ---------- opening and closing ----------
  async function begin(firstReply) {
    open = true; ttsBroken = false; g("voice").hidden = false; document.body.classList.add("voiceopen");
    if (document.activeElement && document.activeElement.blur) document.activeElement.blur();
    g("vwho").textContent = (hooks.name && hooks.name()) || "Interviewer";
    g("vfinal").hidden = true; g("vretry").hidden = true;
    ++token;
    await after(firstReply);
  }
  function resume() {                    // coming back from chat mid-interview
    open = true; g("voice").hidden = false; document.body.classList.add("voiceopen");
    if (document.activeElement && document.activeElement.blur) document.activeElement.blur();
    ++token; return hooks.lastReply ? after(hooks.lastReply()) : listen();
  }
  function close() {
    open = false; ++token; clearInterval(loopTimer); loopTimer = null; cancelSpeech(); releaseMic();
    g("voice").hidden = true; document.body.classList.remove("voiceopen");
  }

  function wire() {
    g("vskip").onclick = () => { ++token; cancelSpeech(); listen(); };
    g("vrepeat").onclick = async () => { ++token; await after(lastReply); };
    g("vchat").onclick = () => { close(); hooks.toChat && hooks.toChat(); };
    let confirmEnd = 0;
    g("vend").onclick = () => {
      if (Date.now() < confirmEnd) { confirmEnd = 0; g("vend").textContent = "End interview"; close(); hooks.end && hooks.end(); return; }
      confirmEnd = Date.now() + 3000; g("vend").textContent = "Tap again to end and get my score";
      setTimeout(() => { if (Date.now() >= confirmEnd) { confirmEnd = 0; g("vend").textContent = "End interview"; } }, 3100);
    };
    g("vscore").onclick = () => { close(); hooks.end && hooks.end(); };
    document.addEventListener("keydown", (ev) => {
      if (!open || ev.key !== " " || state !== "listening" || ["INPUT", "TEXTAREA"].includes(document.activeElement.tagName)) return;
      ev.preventDefault(); g("vdone").click();
    });
  }
  document.addEventListener("DOMContentLoaded", wire);

  return {
    init, supported, openMic, releaseMic, level, begin, resume, close, get caps() { return caps; },
    isOpen: () => open, get hooks() { return hooks; }, set hooks(h) { hooks = h; },
  };
})();
