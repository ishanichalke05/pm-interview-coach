/* common.js - small helpers shared by the Interview and History pages. */
const $ = (id) => document.getElementById(id);

function el(tag, className, text) {
  const e = document.createElement(tag);
  if (className) e.className = className;
  if (text !== undefined) e.textContent = text;   // textContent, never innerHTML: no injected HTML
  return e;
}

async function post(url, body) {
  const r = await fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  const data = await r.json().catch(() => ({ error: "The server sent an unreadable reply" }));
  if (!r.ok) throw new Error(data.error || ("HTTP " + r.status));
  return data;
}

const STAR_PATH = "M12 2.5l2.9 6.1 6.6.8-4.9 4.6 1.3 6.6L12 17.3 6.1 20.6l1.3-6.6L2.5 9.4l6.6-.8z";
const LEVEL_ICON = { Beginner: "\ud83c\udf31", Intermediate: "\ud83d\ude80", Advanced: "\ud83d\udc51" };
const SVG = "http://www.w3.org/2000/svg";

function starsEl(n, total, popFrom, dark) {
  const wrap = el("span", "starrow" + (dark ? " dark" : ""));
  for (let i = 0; i < total; i++) {
    const s = document.createElementNS(SVG, "svg"); s.setAttribute("viewBox", "0 0 24 24");
    const path = document.createElementNS(SVG, "path"); path.setAttribute("d", STAR_PATH);
    const on = i < n;
    path.setAttribute("class", (on ? "on" : "off") + (on && i >= popFrom ? " pop" : ""));
    s.append(path); wrap.append(s);
  }
  return wrap;
}

function ringEl(frac, size, stroke, color, cls) {
  const r = (size - stroke) / 2, c = 2 * Math.PI * r;
  const svg = document.createElementNS(SVG, "svg"); svg.setAttribute("viewBox", "0 0 " + size + " " + size);
  const mk = (klass) => {
    const x = document.createElementNS(SVG, "circle");
    x.setAttribute("cx", size / 2); x.setAttribute("cy", size / 2); x.setAttribute("r", r);
    x.setAttribute("fill", "none"); x.setAttribute("stroke-width", stroke); x.setAttribute("class", klass); return x;
  };
  const track = mk("track"), prog = mk(cls);
  if (color) prog.setAttribute("stroke", color);
  prog.setAttribute("stroke-dasharray", c); prog.setAttribute("stroke-dashoffset", c);
  svg.append(track, prog);
  requestAnimationFrame(() => requestAnimationFrame(() => prog.setAttribute("stroke-dashoffset", c * (1 - Math.max(0, Math.min(1, frac))))));
  return svg;
}

function confetti() {
  if (window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  const box = el("div", "confetti");
  const colors = ["#ffb800", "#ff5d73", "#3b82f6", "#22c55e", "#a855f7", "#14b8a6"];
  for (let i = 0; i < 70; i++) {
    const p = el("i"); p.style.left = Math.random() * 100 + "%"; p.style.background = colors[i % colors.length];
    p.style.animationDuration = 1.8 + Math.random() * 1.8 + "s"; p.style.animationDelay = Math.random() * 0.5 + "s";
    p.style.transform = "rotate(" + Math.random() * 360 + "deg)"; p.style.borderRadius = Math.random() > 0.5 ? "50%" : "2px";
    box.append(p);
  }
  document.body.append(box);
  setTimeout(() => box.remove(), 4500);
}

function scoreColor(s) { return s >= 75 ? "var(--good)" : s >= 50 ? "var(--mid)" : "var(--bad)"; }
function bandName(s) { return s >= 75 ? "Advanced-level answer" : s >= 50 ? "Solid answer" : "Keep building"; }
const dimIcon = (s) => (s === null || s === undefined ? "\u2796" : s >= 4 ? "\ud83d\udfe2" : s >= 3 ? "\ud83d\udfe1" : "\ud83d\udd34");
function mmss(sec) { sec = Math.max(0, Math.round(sec)); return Math.floor(sec / 60) + ":" + String(sec % 60).padStart(2, "0"); }

/* One bar per skill that applies to this question type, with the quote that earned the score. */
function dimBars(box, dims, scores, evidence) {
  const fills = [];
  for (const d of dims) {
    const score = scores[d.key] === undefined ? null : scores[d.key];
    const wrap = el("div", "dim");
    const row = el("div", "row");
    const lab = el("span", ""); lab.append(el("span", "badgeicon", dimIcon(score)), document.createTextNode(" " + d.label));
    lab.append(el("span", "wt", " \u00b7 " + d.weight + "%"));
    row.append(lab, el("span", "", score === null ? "n/a" : score + " / 5"));
    const bar = el("div", "bar"); const fill = el("div", "fill");
    fill.style.background = score === null ? "transparent" : scoreColor(score * 20 - 10);
    bar.append(fill); fills.push([fill, score === null ? 0 : score * 20]);
    wrap.append(row, bar);
    if (evidence && evidence[d.key]) wrap.append(el("div", "quote", "\u201c" + evidence[d.key] + "\u201d"));
    box.append(wrap);
  }
  requestAnimationFrame(() => requestAnimationFrame(() => fills.forEach(([f, w]) => { f.style.width = w + "%"; })));
}

/* The private model answer: an outline to learn from, and where your answer differed. */
function modelAnswer(box, m) {
  if (!m) { box.append(el("p", "hint", "No model answer this time (it could not be generated).")); return; }
  const d = el("details", "model");
  d.append(el("summary", "", "\ud83d\udd12 Model answer outline (private, only for you)"));
  d.append(el("p", "hint", "A way a strong answer could be structured. There is no single right answer."));
  const ol = el("ol"); m.outline.forEach((t) => ol.append(el("li", "", t))); d.append(ol);
  if (m.differences && m.differences.length) {
    d.append(el("h4", "", "Where your answer differed"));
    const ul = el("ul"); m.differences.forEach((t) => ul.append(el("li", "", t))); d.append(ul);
  }
  box.append(d);
}

/* Weakest-skill card and a bar per skill with a trend arrow. */
function skillsPanel(box, p) {
  box.innerHTML = "";
  if (!p || !p.skills || !p.skills.length) {
    box.append(el("p", "hint", "Your skill profile appears after your first graded interview."));
    return;
  }
  if (p.weakest) {
    const c = el("div", "focus");
    c.append(el("div", "ficon", "\ud83c\udfaf"));
    const t = el("div", "");
    t.append(el("strong", "", "Focus skill: " + p.weakest.label), el("div", "hint", "Average " + p.weakest.avg + " out of 5. The next question aims at it."));
    c.append(t); box.append(c);
  }
  const list = el("div", "skills");
  for (const s of p.skills) {
    const row = el("div", "skill");
    const trend = s.trend === null ? "" : (s.trend > 0 ? " \u25b2" : s.trend < 0 ? " \u25bc" : " \u2013");
    row.append(el("span", "sname", s.label), el("span", "sval", s.avg + trend));
    const bar = el("div", "bar"); const f = el("div", "fill"); f.style.background = scoreColor(s.avg * 20 - 10); f.style.width = (s.avg * 20) + "%";
    bar.append(f); row.append(bar); list.append(row);
  }
  box.append(list);
}
