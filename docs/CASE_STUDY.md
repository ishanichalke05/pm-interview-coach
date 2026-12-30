# Case study: PM Interview Coach

**Role:** sole builder (product, design, code). **Stack:** Python, Flask, vanilla JS, Anthropic and OpenAI-compatible LLM APIs.

## Problem
PM interview practice is hard to get: friends are inconsistent, mock interviews cost money, and generic
chatbots say "great answer" to everything. I wanted a practice partner that interviews like a person, grades
against an explicit rubric, and shows whether I am actually improving.

## Users and goal
One candidate preparing for PM interviews (me). Goal: more reps, honest feedback, and a clear next skill to work on.

## What I built
- An interviewer prompt assembled from a question, case context, key points, level, and "levers" (probe, challenge, change a constraint).
- A grader (LLM-as-judge) with anchored 1 to 5 scoring, temperature 0, JSON output with one retry.
- A per-type rubric: nine skills, different weights for each of five question types.
- Progression: stars need score and minimum skills, with a cap when a key skill is very weak.
- A weakest-skill loop that picks the next question, a 30-minute timer, a private model answer, and a saved history.

## Key decisions
1. **Rubric by type, not one for all.** A metrics question and a behavioral story test different things; one weight table made scores meaningless.
2. **Cap rule.** An average hides a fatal gap (no metric at all), so a heavy skill scoring 1 caps the total at 49.
3. **Separate interviewer and grader models.** Cheap or open-source model for conversation, stronger one to grade.
4. **Fake data only, local only.** Key stays in environment variables; data stays in a git-ignored folder.
5. **Single user.** Skipped logins and hosting to focus on the learning loop.

## Testing
90 automated checks (59 rules, 31 API) plus a headless-browser test of the full flow, including timer expiry.

## What I would do next
Calibrate the judge against 10 hand-graded interviews and report agreement; tune thresholds from real data;
add simulated candidates so the grader can be regression-tested on every change.

## What I learned
Most of the value was in the rubric and the failure cases (judge returns chatter instead of JSON, timer ends mid-answer, practice runs shouldn't change level), not the model call.
