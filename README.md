# PM Interview Coach

A practice product-management interviewer you can talk to. It asks a realistic case question, probes your answers
like a real interviewer, grades you against a rubric that changes by question type, shows you a private model
answer, and keeps a personal history so you can see yourself improve.

It runs on your own computer. Your key stays on the server side and your data stays in a local folder.

![Home](docs/img/01-home.png)

## What it does

- **Five question types:** Product design, Product strategy, Metrics and execution, Behavioral, Estimation.
- **A rubric per type.** Nine skills exist, but each type grades only the ones that matter for it, with its own
  weights (for example Metrics and execution puts 40% on metrics judgment; Behavioral puts 30% on ownership and 30% on evidence).
- **30-minute timed interviews** with a countdown. The interviewer is told to wrap up in the last 5 minutes and the
  interview ends and is graded when time runs out. Turn it off for open-ended practice.
- **A tagged question bank** (17 questions, fictional companies, fake data). Each question has a type,
  difficulty, style (Big tech / Fintech / Startup / AI) and focus skills. Add your own on the Configure page.
- **A weakest-skill loop.** The app tracks your average per skill, picks your weakest one, and "Aim at my weakest
  skill" chooses the next question to train it.
- **A private model answer after every interview:** an outline of a strong answer and where yours differed.
- **Levels and stars:** Beginner, Intermediate, Advanced. Stars need a high enough score *and* minimum skill levels,
  and a clear weak spot blocks promotion.
- **15 interviewer levers** (probe metrics, challenge an assumption, change a constraint, reveal data, ...), unlocked by level.
- **Two ways to interview:** a **voice interview** (a full-screen call: the interviewer speaks, you answer out loud,
  no chat box) or the **chat interview** for quiet places. Both start from a simple start screen with a microphone check.
- **Pauses to think are respected.** The voice interview never cuts you off: if you go quiet for 10 seconds it only
  *asks* whether you are done. Say "let me think for a bit" and the interviewer says "sure, take your time", waits
  2 to 3 minutes (depending on the question type), then checks in.
- **Natural voices and accurate listening:** natural neural voices (free, via `edge-tts`) and Whisper speech recognition,
  either free offline on your own computer (no key) or through a free Groq key. Without them, your browser's own
  voice and recognition are used.
- **One personal profile.** Every interview (transcript, scores, evidence, tip, model answer) is saved and
  can be reopened on the History page. Practice-only interviews are graded and saved but do not change your level.
- **Your choice of model:** Claude, Grok, Groq, OpenRouter, local Ollama or any OpenAI-compatible URL. The
  interviewer and the grader can use different models.

![Result](docs/img/03-result.png)

## Run it

You need Python and Git. In PowerShell:

```powershell
git clone https://github.com/ishanichalke05/pm-interview-coach.git
cd pm-interview-coach
py start.py
```

That's it. It installs what's missing and opens the app in your browser. On the start screen, **choose a model and
paste your key once**. It is checked, then remembered on your computer (in Windows Credential Manager, outside the
project folder, never on GitHub). Next time there is nothing to paste. "Forget my key" removes it.

| Choice | Cost | Get a key |
|---|---|---|
| Groq (open-source models) | **Free** | https://console.groq.com/keys |
| Claude (Anthropic) | Paid, best grading | https://console.anthropic.com/settings/keys |

The free model works well for interviews; grading is a little less reliable than with Claude.
Prefer the terminal? Setting `ANTHROPIC_API_KEY` or `GROQ_API_KEY` before `py start.py` works too, and wins over a saved key.

Other models (Grok, OpenRouter, a local Ollama model, any OpenAI-compatible URL) can be set on the **Configure** page.

![Voice interview](docs/img/08-voice.png)

## Voice interview

Choose **Voice interview** on the start screen, allow the microphone, and say "hello" in the quick check. Then:

- The orb shows whose turn it is: blue when the interviewer speaks, green when it is your turn, amber while it thinks.
- Take your time. Silence before you start never ends your turn; after 10 seconds you get a gentle "still thinking?" prompt.
- Say something like "let me think for a minute" and the interviewer waits (2 to 3 minutes by question type), then asks if you are ready.
- After you have spoken, a long pause only asks "Are you done?". Say more and the question goes away. Press **Space** or
  **I'm done answering** to send at once, or **Give me a moment** for a minute of quiet.
- **Switch to chat** at any time. The full transcript is shown after the interview and saved on the History page.
- Use headphones if you can: it stops the interviewer's voice reaching your microphone.

**How your voice is listened to (best to simplest):**

| Option | Key? | How |
|---|---|---|
| Whisper on your computer | none | `py -m pip install faster-whisper` (about 300 MB, plus a 150 MB model on first use). Private and accurate. |
| Whisper on Groq | free Groq key | Connect Groq on the start screen. Audio goes to Groq. |
| Your browser (Chrome/Edge) | none | The default if neither is set up. Audio goes to the browser's cloud, so use practice content only. |

The only voice setting on the page is the interviewer's voice (and the language).
The natural voices use the unofficial `edge-tts` package; if it is unavailable the app falls back to the browser voice.

## The rubric

Weights per question type (blank = not graded for that type):

| Skill | Design | Strategy | Metrics | Behavioral | Estimation |
|---|---|---|---|---|---|
| Clarifies and scopes | 15 | 10 | 15 |  | 20 |
| Structure and communication | 15 | 15 | 10 | 20 | 25 |
| User and problem insight | 25 |  |  |  |  |
| Business and market reasoning | 5 | 30 |  |  |  |
| Prioritisation and decisiveness | 15 | 20 | 15 |  |  |
| Metrics and data judgment | 10 | 5 | 40 |  | 45 |
| Trade-offs, risks and adaptability | 15 | 20 | 20 | 20 | 10 |
| Ownership, influence and learning |  |  |  | 30 |  |
| Evidence and depth |  |  |  | 30 |  |

Each skill is scored 1 to 5 against written anchors. A heavily weighted skill (20 or more) that scores 1 caps the
total at 49. All numbers are constants at the top of `scoring.py`; they are starting guesses, so check them by
grading a handful of interviews yourself and adjust.

## Levels and stars

A star needs a score (40 / 62 / 82 by level) **and** minimum skills: Beginner needs clarifying, structure and the main
skill of the type at 3+; Intermediate adds prioritisation and metrics at 3+ with nothing below 2; Advanced adds
trade-offs at 4+. Three stars promote you. The first 3 interviews are a provisional placement.

## Public demo (optional)

The app can run as a free public demo: visitors get a few real AI interviews on a free open-source model (via Groq),
each with their own private profile, then are pointed to this repo to run their own copy.

Set these on the host (see `render.yaml`): `DEMO=1`, `GROQ_API_KEY` (enter it in the host's dashboard, never in a file),
`DEMO_MODEL`, and optionally `DEMO_MAX_INTERVIEWS` (default 3 per visitor), `DEMO_DAILY_CAP` (default 100 per day
for the whole site). In demo mode the Configure page is closed, visitor data is deleted after 3 days, and the
interviewer and grader both use the free model. Your normal local copy is unaffected: demo mode is off unless `DEMO=1`.

## Where things are saved

- `data/players.json`: your profile and every interview's details.
- `transcripts/`: raw transcripts.
- `config.json`: your Configure settings.

All three are in `.gitignore`. Delete them to start fresh.

## Tests

```powershell
py tests/test_rules.py     # scoring, bank, levers, prompts
py tests/test_api.py       # server flows with a faked model
py tests/test_demo.py      # public demo mode: limits, private data, closed settings
py tests/test_voice.py     # voice endpoints (Whisper and natural voice, faked)
py tests/test_connect.py   # connecting a model and saving the key safely
py scripts/check_repo.py   # before pushing to GitHub: scans for keys and personal data
```

## Project layout

```
app.py              Flask server and API
scoring.py          rubric, weights, levels, star rules
grader.py           LLM-as-judge and model answer
question_bank.py    tagged questions and the picker
levers.py           interviewer levers by level
prompt_builder.py   builds the interviewer prompt
players.py          profile, history, skill stats
config_store.py     Configure settings
demo.py             public demo mode (off by default)
voice.py            Whisper listening and natural voices
secrets_store.py    remembers your key outside the project folder
llm.py              model providers
static/             pages (interview, history, configure) and voice.js
tests/  scripts/  docs/
```

## Privacy notes

Chrome and Edge voice recognition usually sends audio to the browser vendor. Use practice content only. The
question bank uses fictional companies and fake data.

## Limitations

The grader is an LLM and can be inconsistent; treat scores as feedback, not a verdict. One local user only, no login.

Licensed under MIT (see LICENSE).
