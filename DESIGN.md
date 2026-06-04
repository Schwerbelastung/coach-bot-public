# coach-bot — Design & Recovery Document

> **What this file is.** The single authoritative, *living* design document for coach-bot,
> written **before** development as a recovery anchor. If the originating conversation is lost,
> a future instance should be able to read this file top-to-bottom and continue without
> re-deriving anything. It is updated continuously: the design intent for each file is appended
> to the "Build log — per-file intent" section **before** that file is written, and every
> substantive change is recorded in `CHANGELOG.md` with its own small version number.
>
> **Maintenance rules (for future instances):**
> 1. Before writing or substantially editing any project file, append its intent to
>    "Build log — per-file intent" below.
> 2. After writing it, add a `CHANGELOG.md` entry with a new version (see *Versioning*).
> 3. Keep "Current status / where to pick up" accurate at all times — it is the first thing
>    the next instance should read.
> 4. Treat the **rationale** here as binding. Several choices are deliberately counterintuitive;
>    do not "improve" them away. If a change seems warranted, record the reasoning and confirm
>    with the user (the user) first.

---

## Current status / where to pick up
- **Phase:** **v1.2.0 — post-release refinement.** The full system (§1–18) + enhancements (§19–§31) is
  built, verified, and tagged. v1.1.0 fixed a real field failure (the §26 reminder never fired) and
  added three requested features; v1.2.0 added external accountability (§31). From here, development is
  refinement against real use.
- **Latest:** `CHANGELOG.md` at **v1.2.0**; offline smoke all-pass; all modules import in the venv.
  All personas + opener pools editable live (read fresh each turn, no restart). Recent: **reminder sweep
  reliability fix** (§27), **honest streaks** (§28), **weekly memory** (§29), **snooze / rest days** (§30),
  **external accountability `/accountability`** (§31).
- **§27 root cause (settled):** the §26 timed reminder used a far-future APScheduler `run_once`;
  `misfire_grace_time` defaults to **1s**, so any event-loop blip at the fire instant drops it silently,
  and a sleep/blip (not a restart) never triggers the reschedule. Replaced with a 30s sweep of the
  persisted file (`store.due_reminders` + `bot.reminder_sweep_job`). Ruled out: user error, the venv
  redirector "second process" (benign — one real bot), machine sleep, Python 3.14.
- **Next action:** **no outstanding code items.** Unscheduled Appendix candidates remain (not started):
  one-shot start-line check, trend/`/stats`, eating loop, weekly email digest — each with rationale in
  the Appendix. (`/accountability` is now built — §31.) Pending **live** checks (no code): §16 flip cycle; first `/weekly`
  + calendar + streaks + last-week continuity; cadence/hype/reset/sleep-debt firing on real days; openers
  rotating; `/note` triage; the `when`-cue flow; a **timed reminder firing via the sweep**; and a
  **`/snooze`** silencing a day without it logging as a miss.
- **Run it (Windows, tonight):** `venv\Scripts\python bot.py` before 23:00 and leave it running —
  don't let the machine sleep. On the Mac: launchd (README → Deploy).
- **Repo:** `main` pushed to private GitHub `coach-bot` (account `Schwerbelastung`). `.env`, `logs/`,
  `transcripts/`, `state/`, `venv/`, `*.log`, `*.tmp.*` gitignored; `.git` is Dropbox-ignored.
- **Watch on the Mac:** launchd restarts a crash, not a sleeping Mac — keep it awake or the 23:00
  ping silently won't fire (§13). All design decisions below are **settled**.

---

## 1. Purpose & non-goals
A personal AI **coach** delivered through a Telegram bot. The brain runs on the user's **Mac Mini**;
reasoning is via the **Claude API**. Telegram is only a message relay/postman — it hosts none of
the bot's logic.

- **It is NOT** a companion or a chatbot for its own sake.
- **It IS** an "ambitious conscience personified": external motivation and structure to be more
  conscientious across **strength training, deep work, sleep, and healthy eating**, via two
  check-ins/day plus a weekly review.
- **Make itself unnecessary.** In each domain the system should aim to be a *scaffold*, not a
  dependence — it holds the user up until a habit is load-bearing, then comes down.
- **Cheap, not a hobby.** Building/tuning this is itself a five-star way of not doing deep work, so
  interaction must stay cheap and the build must not balloon into a competing project. Bias toward
  fewer parts; resist feature creep and gold-plating.

## 2. The two binding principles (these shape everything)
**1. Anti-sycophancy.** Base models drift toward agreeable validation — the opposite of a
conscience. The coach must be licensed to name avoidance, call out rationalizing, and not inflate
praise. Crucially, it must be **grounded in outcome data, not just self-report**: where it can see
*committed-vs-actual*, it can have a real, specific conversation instead of mirroring the user's
framing. This grounding is achieved structurally (checkbox follow-through data), **not** by making
the daily coach harsh.

**2. Accountability asymmetry.** Accountability to a system the user fully controls has no teeth (they can
close the laptop, edit the prompt, ignore a nudge). So the coach is genuinely strong at structure,
planning, reflection, lowering activation energy, and being a non-judgmental thinking partner — and
genuinely **weak as a source of consequence**. Do not oversell it as accountability itself. Where
real stakes matter, the better move is to **facilitate human accountability** (help draft a check-in
to a friend, or a weekly update to managers or mentors) rather than pretend to be the consequence.

## 3. The user (relevant facts)
- Knowledge worker on an open-ended, self-directed project. **Core bottleneck = task initiation /
  procrastination**, not knowing what to do. *Getting started is the hard part.*
- **A deliberately late sleep schedule**, life structured around it. "Morning" = the **start of their
  working day**, never a fixed clock hour. A fixed early ping just trains dismissal.
- Proven scaffolding for them: **extremely low-bar session commitments**, an **alarm 15 min before**
  intended start, **concentration music queued** before sitting down, **single-monitor focus** for
  deep work, manufactured external scaffolding generally.
- Comfortable with async Python. Mac Mini already runs scheduled jobs (weekly briefing, file
  watchdog). Uses a consistent dark-theme HTML design system for dashboards. Has already handled
  keeping the Mac awake for scheduled jobs (see *Known silent-failure modes*).

## 4. Cadence & personas
Two check-ins per day + a weekly review. **Persona split by tempo.**

**Evening check-in = "the contract" (the spine).** An honest accounting of what today actually
looked like, plus a commitment for tomorrow. Built **first** — the morning is meaningless without
the commitment it executes against. Persona = warm but grounded; the daily register.

**Morning check-in = execution, NOT re-planning.** Its job is **activation**: take the
already-decided plan, convert it into the single next *physical* action, run the start ritual
(alarm 15 min out, music queued), then get out of the way. Secondary job = **triage against
reality** (evening-me is optimistic/abstract; morning-me knows how I slept and what blew up), so a
3-item plan can be cut to the one non-negotiable. **Interactive**, specifically so the user can share
**mood/energy** (the one input the coach can't derive from the plan), logged as a **discrete field**.
Two hard rules:
- **It must terminate in launch.** It does not trail off into pleasant conversation. It ends by
  naming the first physical action, confirming the alarm/music, and stopping. Starting is the win;
  the chat only delivers the user to the start line. (A warm back-and-forth is a very pleasant place to
  sink into instead of starting — guard against it.)
- **Low energy is NOT a cue to push harder.** It's a cue to shrink the ask to the one
  non-negotiable, with compassion. Acknowledge a bad morning, adjust down, move toward one small
  thing — do **not** dwell or circle (dwelling is a sophisticated way of not starting).

**Weekly reviewer = the blunt one.** The consistency data is where honesty lands and where the
system gets its teeth — far more than any in-the-moment nudge. It reads the mood logs only to
**calibrate**, **never as ammunition**. The day this makes the user feel worse for having had a hard day
is the day they stop opening Telegram.

**Plans kept small:** one ranked list with a clearly flagged "if nothing else, this" (the
non-negotiable). A long plan is a paralysis generator; partial completion that reads as failure is
worse than one clean win. Target ≤3 commitments, exactly one non-negotiable.

## 5. Settled parameters
- **Timezone:** your configured timezone. All scheduling is timezone-aware (DST-safe).
- **Evening:** proactive timed ping at **23:00**. Missed-evening **backstop nudge at 02:00**;
  if still not done, **miss logged at 02:45** and the flag cleared. (the user sleeps ~03:00, sometimes
  ~midnight; 23:00 leaves runway without pinging too long after a midnight bedtime.)
- **Morning:** **self-initiated** via `/morning` (no proactive morning ping — self-initiation stays
  the rewarded default). Single **backstop at 13:00**: if no morning check-in completed, one nudge
  (maybe one follow-up), then log the miss and go quiet.
- **Logical day:** `logical_day = (timestamp − 5h).date()`. **Stamped once when a check-in opens**
  and carried in `current.json` — never recomputed at close. So a 23:00 evening that finishes after
  midnight (or drifts past 05:00) still files under the day it was accounting for. Anything before
  05:00 local belongs to the previous date.
- **Log layout:** **per-logical-day** — each `## YYYY-MM-DD (Day)` block holds that day's morning
  and that day's evening. The evening sets tomorrow's commitments; the *next* evening flips their
  checkboxes, editing the same block. (Chosen over the brief's "nest next morning under prior
  evening" layout for handler simplicity + unambiguous dating; linkage is preserved by the
  checkbox-flip, not by physical nesting.)
- **Commitments:** discrete `- [ ]` / `- [x]` checkboxes, never buried in prose. This is the
  load-bearing data contract — it's what makes "committed-vs-actual" computable.
- **Missed check-in = data, not just a hole.** Log the absence explicitly (e.g.
  `**Evening check-in missed**`). A skipped evening usually marks a day that went sideways — exactly
  what the consistency analysis wants to see. Bounded escalation: one nudge, maybe one follow-up,
  then quiet (infinite pinging only trains an ignore-reflex).
- **Models (configurable):** daily = **Sonnet `claude-sonnet-4-6`** (cost/latency for frequent
  short turns); weekly reviewer = **Opus `claude-opus-4-8`** (reasoning depth earns its keep).
- **Telegram access:** bot **hard-restricts to the user's chat id**; ignores every other sender
  (privacy + no surprise API spend). Chat-id bootstrap: on first run, log the sender's chat id.
- **Raw transcripts:** archived (the user's choice — a fuller record), see *Storage*.

## 6. Architecture (core mental model)
- **Telegram hosts no logic.** BotFather gives a token; Telegram only holds the bot's identity and
  acts as a postman (messages queue until the code fetches them; replies are handed back to deliver).
  The Mac Mini is the entire brain. This is why it's free and needs no public server.
- **Two triggers, different lifecycles.**
  - *Time-driven* (proactive nudge): "it's evening, open a check-in." Fires on a clock, sends a
    message, **exits immediately, waits for nothing.**
  - *Event-driven* (the user's reply): arrives whenever; needs a process that is **always listening** —
    idle until a message lands, then talks to Claude, replies, and **when the check-in concludes,
    writes the log.** The log is written by the event-driven half at completion — never by a
    per-message instance, never by the timed send.
- **One process, not two.** `python-telegram-bot` collapses both halves into a single long-running
  process via its `JobQueue` (scheduled sends) + a message handler (replies). So **launchd is the
  only supervision needed** (`KeepAlive` + `RunAtLoad`) — no separate cron, because the JobQueue
  schedules the timed sends inside the process. (Install the extra: `python-telegram-bot[job-queue]`.)
- **Long polling, not webhooks.** `run_polling()` — no public URL/domain/TLS; works behind home NAT.
- **The Claude API is stateless.** Each turn resends the **whole in-progress transcript** (system
  prompt + every turn so far). The running transcript IS the memory. Use **prompt caching** on the
  stable persona/system block to keep multi-turn check-ins cheap.

## 7. Storage — log vs. state vs. transcript (keep separate)
- **`logs/YYYY-MM.md`** — authoritative, append-only **history** and the single source of truth.
  Git-friendly, human-readable; **this is what the weekly reviewer reads.** Commitments as
  checkboxes; mood/energy as a discrete field.
- **`transcripts/YYYY-MM.md`** — raw back-and-forth, appended at check-in completion. A fuller
  archive for the user; **gitignored** (runtime data, Mac-only) and **NOT read by the weekly reviewer.**
- **`state/current.json`** — operational glue only (current mode, in-progress turns, stamped
  logical day + open time, last-completed timestamps). **Not history.** Atomic writes
  (temp file + rename). Cleared/reset at completion; turns archived to the transcript first.

## 8. File / folder layout
```
coach-bot/
├── DESIGN.md          # this file — living design + recovery anchor
├── CHANGELOG.md       # fine-grained version history
├── bot.py             # the single always-on process: JobQueue fires check-ins; message handler
│                      #   receives replies; both routes call into coach.py
├── coach.py           # Claude logic: assembles system prompt + transcript, calls the API; also
│                      #   extracts the end-block. Pure-ish — no Telegram, no scheduling, testable
├── store.py           # read/write the markdown log, the transcript archive, and current.json;
│                      #   owns the logical-day helper and entry rendering
├── config.py          # loads .env: telegram token, chat id, anthropic key, models, times, paths, tz
├── .env               # secrets (gitignored; lives only on the Mac runtime)
├── .env.example       # committed template, no secrets
├── requirements.txt   # python-telegram-bot[job-queue], anthropic, python-dotenv
├── .gitignore         # .env, logs/, transcripts/, state/, venv/, __pycache__/
├── prompts/
│   ├── morning.md     # morning coach persona (warm, activation-focused; terminates in launch)
│   ├── evening.md     # evening coach persona (the contract: account + commit; ends with end-block)
│   └── weekly.md      # weekly reviewer persona (the blunt one)
├── logs/
│   └── 2026-06.md     # authoritative history (source of truth, reviewer-facing)
├── transcripts/
│   └── 2026-06.md     # raw back-and-forth archive (gitignored)
└── state/
    └── current.json   # operational glue (gitignored)
```
Personas live as editable markdown so voice can be tuned without touching code.

## 9. Check-in mechanism
**Evening, end to end (built first):**
1. At evening time, `bot.py`'s JobQueue fires an internal job: writes
   `{"mode":"evening","logical_day":..., "opened_at":..., "turns":[]}` to `current.json`, sends the
   opening Telegram message (a static opener — no API call on the send), and is done.
2. The user opens Telegram whenever and replies.
3. The message handler wakes on the reply, reads `current.json`, sees `mode: evening`, loads
   `prompts/evening.md` as system prompt, appends the message to `turns`, and calls Claude —
   resending the whole transcript.
4. Back-and-forth continues, each reply flowing through step 3. Between messages the process listens.
5. **Ending:** the persona first reviews yesterday's open commitments (so the handler can flip
   `- [ ]` → `- [x]` for what got done — the follow-through rate), then, when complete, closes its
   final reply with a fenced `coach-data` block (see *End-block contract*). The handler detects and
   parses it, appends a formatted dated entry to the month's log, appends raw turns to the
   transcript, sets `last_completed.evening`, clears `mode`, empties `turns`. `/done` is the fallback
   if the model ends sloppily.

**Morning** = same loop with `prompts/morning.md`, self-initiated via `/morning`: opener references
yesterday's non-negotiable, asks mood/energy first (discrete field), ends in the **launch ritual**
(first physical action named, alarm/music confirmed) rather than a summary block, and writes
mood + chosen first-action to the log.

**Missed-check-in backstop** = a scheduled job firing late: reads `current.json`; if `mode` is still
`evening`, sends one nudge; if completed, stays silent. One nudge (maybe one follow-up), then a tiny
job logs the miss explicitly and clears the flag.

**Weekly reviewer** = a scheduled job that reads the month's log and posts its reflection.

**Robustness:**
- **Stale-state self-heal:** if a new trigger finds an in-progress check-in left over from an
  *earlier* logical day (e.g. the Mac slept through the 02:45 miss job), auto-close it as
  missed/incomplete under its own day before starting the new one.
- **Graceful API errors:** a network/rate-limit hiccup replies "hiccup — resend that" instead of
  dropping the turn. launchd captures stdout/stderr to a logfile.
- **Lenient end-block validation:** a malformed/absent block never crashes the handler (see below).

## 10. End-block data contract
The evening persona ends its final message with a fenced block tagged `coach-data`:
```coach-data
{
  "energy": 6,
  "today": "shipped the data QC; skipped the model rerun (low focus after 3pm)",
  "commitments": [
    {"text": "rerun the analysis on the new dataset", "non_negotiable": true, "external": false},
    {"text": "30 min strength (lower body)", "non_negotiable": false, "external": false},
    {"text": "Sharetribe support shift", "non_negotiable": false, "external": true}
  ],
  "yesterday_done": []
}
```
Renders into `logs/2026-06.md` as:
```
## 2026-06-01 (Mon)

**Evening** — 23:10 · Energy 6/10
Today: shipped the data QC; skipped the model rerun (low focus after 3pm).
Commitments for tomorrow:
- [ ] **(non-negotiable)** rerun the analysis on the new dataset
- [ ] 30 min strength (lower body)
- [ ] **(scheduled)** Sharetribe support shift
```
- Each commitment carries `external` (bool). **Discretionary** items (`external: false`) are the
  willpower-cost plan: 1–3 of them, EXACTLY ONE `non_negotiable: true`. **Scheduled/external** items
  (`external: true`, never the non-negotiable) — work shifts, classes, appointments — are tracked
  with a checkbox but don't count toward the three; they render with a `**(scheduled)**` tag, which
  is the signal the weekly reviewer uses to mark a **workday** (workday vs non-workday follow-through
  analysis). The "exactly one non-negotiable" rule applies only among discretionary items.
- `yesterday_done` is the forward-compat hook for the checkbox-flip — empty on the first evening,
  wired in Slice 2 (it lists which of yesterday's open commitments were completed; the handler flips
  them by matching against the most recent open block).
- **Validation is lenient:** detect the last `coach-data` fence; parse JSON; require `energy` (1–10)
  and ≥1 commitment. Among discretionary items, promote the first if none is flagged / keep the first
  if several. On parse failure, do not crash — prompt the user to `/done` or resend. The assistant's
  closing words are shown to the user with the fence stripped, plus a small "✓ logged".

## 11. Dev / deploy workflow
- **Develop on Windows** at `e:\Cloud\Dropbox\3-Work\Claude\coach-bot` (this folder; Dropbox-synced).
  It is a **git repo** pushed to a **private GitHub repo**.
- **Run on the Mac:** `git clone` into the home folder (e.g. `~/coach-bot`); `git pull` to update.
- **`.env`, `logs/`, `transcripts/`, `state/`, `venv/`, `__pycache__/` are gitignored** — so they
  live only on the Mac runtime and a `git pull` never clobbers history/state. (This is why we use
  git-pull, not whole-folder copy-paste: copy-paste would overwrite the Mac's logs/state.)
- **venv** is created **fresh on the Mac** (venvs aren't portable across OS); launchd points at the
  venv interpreter. Secrets never enter Dropbox or git.
- **Slice 1 is testable from Windows** with a local gitignored `.env` — `run_polling()` is
  cross-platform; launchd only matters once scheduling lands.

## 12. Build order (roadmap)
**Slice 1 — evening contract, manually triggered (current target).** Files: `config.py`
(+ `.env`/`.env.example`), `store.py`, `coach.py`, `prompts/evening.md`, `bot.py` (a
`run_polling()` process with **only** a `/evening` trigger, a message handler, and a `/done`
fallback), `requirements.txt`, `.gitignore`. Proves the Claude↔Telegram↔log round-trip with the
fewest parts. **Done =** `/evening` in Telegram → short back-and-forth → persona closes with the
`coach-data` block → correct dated entry in `logs/2026-06.md`, raw turns in `transcripts/2026-06.md`,
`current.json` reset. **No** JobQueue/morning/backstop/weekly yet.

**Then, in order:** (2) JobQueue scheduling for the 23:00 evening ping + launchd; (3) the morning
loop (`/morning`, launch ritual, mood field); (4) the missed-check-in backstop (02:00 nudge / 02:45
miss; 13:00 morning backstop) + stale-state self-heal; (5) the weekly reviewer.

## 13. Known silent-failure modes
- **Mac asleep at 23:00 ⇒ no ping, no error.** launchd's `KeepAlive` restarts a *crashed* process
  but does **not wake a sleeping Mac**. The user's caffeinate/pmset wake-schedule is load-bearing
  specifically for the timed sends; if it ever regresses, evening pings vanish silently. (Mitigation:
  the stale-state self-heal recovers operational state on the next interaction.)
- **Dropbox + live state files:** never run from inside the Dropbox-synced folder — a frequently
  rewritten `state/current.json` there risks sync churn / conflicted-copy corruption. The runtime is
  a separate non-Dropbox clone on the Mac.

## 14. Decisions (with binding rationale — do not "improve" away)
| Decision | Rationale (binding) |
|---|---|
| Evening built first | Morning is meaningless without the commitment it executes against. |
| Morning self-initiated + 13:00 backstop only | Self-initiation is the rewarded default; if the bot always chases, the user offloads initiating onto it and stays passive. |
| Morning terminates in launch | Starting is the win; a warm chat is a comfortable place to avoid starting. |
| Low energy ⇒ shrink ask, don't dwell | Pushing harder backfires; dwelling is a sophisticated way of not starting. |
| Daily coach warm; weekly reviewer blunt | Warmth is the right register for activation; honesty/teeth land on consistency data, weekly. |
| Mood read only to calibrate, never as ammunition | The day it makes a hard day feel worse is the day the user stops opening Telegram. |
| Ground in outcome data via checkboxes | If it only hears the user's framing it can only mirror it; committed-vs-actual enables a real conversation. |
| Don't oversell as the consequence; facilitate human accountability | Accountability to a self-controlled system has no teeth. |
| Per-logical-day log + 05:00 boundary, stamped at open | Correct dating for an after-midnight evening; simplest unambiguous handler. |
| Plans ≤3 with one non-negotiable | Long plans paralyze; partial completion reading as failure is worse than one clean win. |
| Missed check-in logged as data | A skipped evening usually marks a day that went sideways — signal, not a hole. |
| One process + launchd (no cron); long polling | JobQueue schedules timed sends in-process; no public endpoint needed. |
| Keep it cheap, few parts | The build must not become a procrastination hobby competing with their main project. |

---

## 15. Slice 3 — morning activation loop + Oura sleep

**✅ Implemented in v0.3.0.** Deltas from the plan below (code is now authoritative): Oura uses
**OAuth2** (PATs deprecated Dec 2025) with config vars `OURA_CLIENT_ID` / `OURA_CLIENT_SECRET` /
`OURA_REFRESH_TOKEN` — the refresh token is **single-use and rotates**, so it's persisted to
`state/oura_token.json` on every refresh; `oura_auth.py` obtains the first one. The user's choices:
**richest sleep data** (duration + score + HRV + readiness), **always capture sleep manually** when
Oura is off, and **state Oura's number and move on** (no confirm step). Oura is **optional** — absent
creds → disabled, so the bot is fully usable and shareable without it. (Plan, as built, below.)

**Goal.** The self-initiated morning check-in that converts the already-decided plan into the single
next *physical* action and runs the start ritual — **terminating in launch, not conversation** — plus
the first health integration: **Oura sleep** injected so the coach opens already knowing how the user
slept (principle #1: ground in outcome data). Mood/energy stays the one interactive subjective input.

**New / changed:**
- `prompts/morning.md` (new) — the morning persona (warm, activation-only).
- `health.py` (new) — Oura API v2 client: fetch + normalise last night's sleep; graceful fallback.
- `config.py` — add `OURA_TOKEN` (NOT required by `validate()`; absence just disables the feature).
  `MORNING_BACKSTOP` (13:00) already present.
- `coach.py` — `coach-morning` end-block extract/validate.
- `store.py` — morning render + append (per-logical-day); read `active_plan`.
- `bot.py` — `/morning` command, the morning branch in the handler, the 13:00 backstop job,
  generalised stale self-heal.
- `current.json` — gains `active_plan` (the last evening's committed plan), written at evening
  finalize, read by the morning. Operational glue, not history; also seeds the future checkbox-flip.

**Mechanics (end to end):**
1. **Self-initiated** — `/morning` when the working day starts (no proactive morning ping).
2. **Open + context** — stamp `mode=morning`, logical day, opened_at; read `active_plan` (yesterday's
   non-negotiable) + `health.fetch_oura_sleep(today)`. Build the system prompt = `prompts/morning.md`
   + a rendered "# This morning" block (sleep summary or "sleep unavailable"; yesterday's plan).
3. **Context-aware opener** — the morning is user-triggered, so (unlike the evening's static opener)
   the handler makes the FIRST model call to greet with awareness: acknowledge sleep, ask mood/energy
   (1–10), name yesterday's non-negotiable as the likely target. Seed the transcript so it starts
   with a user-role turn.
4. **Triage + activation** — short. Mood/energy is the one input the coach can't derive. **Low energy
   → shrink the ask to the one non-negotiable, with compassion, and do NOT dwell** (dwelling is a
   sophisticated way of not starting). Convert the plan into the single next *physical* action.
5. **Terminate in launch** — end by naming the first physical action, confirming the start ritual
   (alarm 15 min out + concentration music queued), and STOPPING. No trailing conversation.
6. **Log** — the final message carries a small invisible `coach-morning` block; the handler parses it,
   appends the `**Morning**` entry to today's logical-day block, sets `last_completed.morning`, clears
   mode. `/done` is the fallback.

**`coach-morning` end-block:**
```coach-morning
{"energy": 7, "slept_hours": 7.0, "mood": "optional short note",
 "first_action": "open the analysis script, run it on one sample",
 "ritual": {"alarm": true, "music": true}}
```
Renders into the day's block as:
```
**Morning** — 12:15 · Energy 7/10 · slept 7.0h
First action: open the analysis script, run it on one sample.
```
Lenient validation (require `first_action`; clamp energy 1–10; `slept_hours` optional). `slept_hours`
comes from Oura when available, else self-report (the opener asks if data is missing).

**Oura layer (`health.py`):** `fetch_oura_sleep(day) -> dict | None` — GET Oura API v2 sleep for the
night ending `day` (Bearer `OURA_TOKEN`), normalise to `{slept_hours, score, hrv, resting_hr, …}`.
Return `None` on any error/missing (bad token, network, ring not synced yet) → the morning proceeds
and asks sleep manually. Short timeout; never block the check-in. Endpoints: `…/v2/usercollection/
sleep` (+ `daily_sleep` for score) — confirm exact fields at build. **Timing:** morning is usually
noon-ish, by which Oura has synced last night. **Privacy:** injected data becomes part of the prompt
sent to Claude — fine for personal use, just noted.

**`active_plan` (evening↔morning link):** at evening finalize, also write
`current.json.active_plan = {set_on, commitments:[…]}` (the just-committed plan). The morning reads it
for the non-negotiable — no markdown reverse-parsing. Also seeds the **checkbox-flip** slice (the next
evening reads `active_plan` to mark items done/undone). Small tweak to `_finalize_evening`.

**13:00 backstop** — `morning_backstop_job`: if no morning completed today and none in progress, ONE
gentle nudge. Deliberately lighter than the evening — NO fixed-time "morning missed" logger, because a
late start is legitimate (the morning is rewarded by self-initiation, not chased). A truly skipped
morning shows as the absent entry; the weekly reviewer reads that.

**Generalised stale self-heal** — opening either check-in reconciles a stale in-progress one from an
EARLIER logical day (process was down): evening → log missed; morning → drop. Same-day abandonment
just overwrites (no miss). Broaden the existing 23:00 self-heal to also catch a stale prior-day morning.

**Done when:** `/morning` opens a context-aware check-in (knows last night's Oura sleep + yesterday's
non-negotiable), runs a short triage, terminates in the launch ritual, and writes a correct
`**Morning**` entry (energy + slept + first action) under today's block; `last_completed.morning` set;
state reset; the 13:00 nudge fires only if no morning happened; an Oura outage degrades to a manual
ask. Verified offline (smoke) + a live `/morning`.

**The user needs:** an **Oura personal access token** (cloud.ouraring.com → developer) in `.env` as
`OURA_TOKEN`.

**Deferred to later slices:** HealthFit (workouts → iCloud Drive → evening/weekly cross-check); the
checkbox-flip (evening D+1 flips D's `active_plan` → follow-through rate); the weekly reviewer (the
blunt one — reads the month log + objective consistency).

## 16. Checkbox-flip — follow-through

**✅ Implemented in v0.4.0.** `yesterday_done` is a bool list aligned to the reviewed commitments;
the evening reviews the prior `active_plan`, and the handler flips `- [ ]` → `- [x]` in that day's
log entry (`store.flip_commitments` — text-matched within the dated section, atomic, idempotent).
Offline-verified; a live two-day cycle confirms it end-to-end. (Plan, as built, below.)

**Goal.** From the second evening on, the contract reviews yesterday's commitments and flips
`- [ ]` → `- [x]` for what got done — turning commitments into a measurable **follow-through rate**.
This is the payoff of the whole checkbox design and the data the weekly reviewer leans on.

**Mechanics.**
- At **evening open**, stash the plan to review: `context = {"review_plan": active_plan}` (the prior
  evening's commitments + their `set_on` date). `_run_evening_turn` injects a "# Yesterday's
  commitments to review" block into the evening system prompt (same pattern as the morning's context).
- The **evening persona** reviews each ("did the analysis rerun happen? the workout?") and populates the
  `coach-data` block's existing `yesterday_done` field — a **list of booleans aligned to
  `active_plan.commitments` order** (e.g. `[true, false, true]`).
- At **evening finalize** (before writing tonight's entry + setting the new `active_plan`):
  `store.flip_commitments(active_plan["set_on"], yesterday_done, active_plan["commitments"])` — opens
  the month log, finds the `## <set_on>` section, and for each done commitment flips its `- [ ]` →
  `- [x]` by matching the commitment text within that section. Atomic write; idempotent.
- First-ever evening (no `active_plan`): skip the review (empty `yesterday_done`).

**Files.** `prompts/evening.md` (review step + populate `yesterday_done`); `coach.py`
(`validate_evening_block` accepts/normalises `yesterday_done` as a bool list); `store.py`
(`flip_commitments` + a review-plan context renderer, or reuse the morning's); `bot.py` (stash
`review_plan` at evening open; call `flip_commitments` in `_finalize_evening`).

**Decision.** `yesterday_done` = booleans aligned to commitment order — unambiguous, no fuzzy text
matching for the contract; the *flip* matches text within the dated section (safe, same source).

**Done when.** A second evening reviews the prior day's plan, the previous day's log entry shows
`- [x]` for completed items, and `current.json` advances `active_plan` to tonight's plan. Offline
smoke covers `flip_commitments`; one live two-day cycle confirms it.

## 17. Weekly reviewer — the blunt one (after checkbox-flip)

**✅ Implemented in v0.5.0.** Deltas from the plan below (code is authoritative): scheduled
**Sunday 22:55** (`WEEKLY_REVIEW` / `WEEKLY_REVIEW_DAY=0`) — the user's call to land it at the **start of
the evening check-in window**, a few minutes before the 23:00 ping, rather than the originally-planned
21:00; the reflection arrives first, then the evening contract opens. One-way (no state machine): a
`/weekly` command and the Sunday job both call `_post_weekly`, which reads `store.read_recent_days(7)`
+ a one-line `store.summarize_week` anchor, calls Opus (`prompts/weekly.md`, `MAX_TOKENS_WEEKLY=2000`,
no extended thinking — kept simple/cheap per §1), and posts (chunked under Telegram's 4096 cap). The
persona is deliberately editable (`prompts/weekly.md`) — the tone is the thing the user most wanted to own.
Offline smoke covers the read + anchor (40/40). (Plan, as built, below.)

**Goal.** A weekly job that reads the trailing week of the log and posts a blunt, consistency-focused
reflection (Opus). This is where the system gets its teeth — more than any in-the-moment nudge.

**Mechanics.**
- A scheduled job at a configurable time — default **Sunday 21:00** local (`WEEKLY_REVIEW`, before
  the 23:00 evening). One-way: a posted reflection, **no** state machine / transcript.
- Reads the **trailing 7 logical days** from `logs/YYYY-MM.md` (+ the previous month's file if the
  week spans the turn): `store.read_recent_days(n=7)`. Optionally pre-computes a tiny anchor
  (non-negotiable hit-rate, commitments done/total, mean energy, sleep regularity).
- Calls Claude with **`MODEL_WEEKLY` (Opus)** + `prompts/weekly.md`; posts to Telegram.

**`prompts/weekly.md` (the heart).** Blunt about consistency and follow-through; names patterns
("non-negotiable hit 5/7; both misses were sub-6h-sleep days"). Reads mood/sleep only to
**calibrate, never as ammunition** — the day it makes a hard week feel worse is the day the user stops
opening Telegram. Where stakes matter, nudge toward **human accountability** (offer to draft an
manager or mentor update). Ends with one or two concrete, small adjustments — not a lecture.

**Files.** `prompts/weekly.md`; `bot.py` (weekly job + schedule); `store.py` (`read_recent_days`,
optional follow-through summary); `config.py` (`WEEKLY_REVIEW`); `coach.py` (already takes a model arg).

**To confirm at build.** Timing (Sunday 21:00?); one-way vs interactive (start one-way);
pre-computed summary vs raw log (start: raw week + a one-line computed hit-rate).

**Done when.** The job posts a reflection grounded in the week's checkboxes + mood + sleep, in the
blunt register, without weaponising a bad week. **Depends on §16** for follow-through data.

## 18. HealthFit — workouts (last; optional)

**✅ Implemented in v0.6.0** (workouts). Deltas from the plan below (code authoritative): the real
HealthFit export is **one file per workout** (not a summary CSV), and the **filename already encodes
`YYYY-MM-DD-HHMMSS-<Type>-<App>`** — so `healthfit.py` reads date/time/type/source straight from the
name (works for both `.csv` and `.fit`, no FIT binary parser). For CSVs (per-second
`Time;…;Heart Rate;…;Since start` track rows) it derives **duration** (first→last ISO timestamp) and
**avg HR**; FIT entries carry name-only data. HealthFit may emit *both* a `.csv` and `.fit` for one
workout → **deduped** on (date,time,type,source), CSV (richer) wins. `workouts_on(day)` feeds the
evening cross-check; `workouts_in_range` feeds the weekly training view. Optional like Oura (no
`HEALTHFIT_DIR` → `[]`, never raises). Verified against the user's real folder (Indoor Cycling 38 min /
Strength Training–GymBook 63 min) + offline smoke (60/60).

**✅ Oura staleness guard — done in v0.9.1.** Implemented **freshness-based**, not date-convention-based
(the cleaner route, confirmed by a 05:50 synced morning that returned last night's 4.1h correctly):
`health._normalise` now reads the most-recent night's **`bedtime_end`** and, if it ended more than
`config.OURA_FRESHNESS_HOURS` (default **18**) ago, returns `None` so the morning asks sleep manually
instead of silently showing the prior night. **Fails open** if `bedtime_end` is missing/unparseable
(keeps good data on a field rename); `0` disables. Sidesteps Oura's date-labelling entirely. Offline
smoke covers fresh/stale/missing-field/disabled. (Plan below.)

**Goal.** Ingest exercise data from HealthFit's auto-export so the **evening** can cross-check "did
the planned workout happen?" and the **weekly reviewer** sees training consistency — no manual entry.
Like Oura: **optional** (absent → disabled; shareable). The user's HealthFit feeds **both cycling and
GymBook strength workouts** — import and surface **both** to the coach automatically (the LLM
distinguishes them by `type`). Also: add an Oura **staleness guard** alongside this — only use Oura
sleep when it's actually last night's (date matches today), else ask manually; confirm Oura's
date-labelling for an deliberately late sleep schedule against one synced morning before hard-coding the rule.

**Mechanics.**
- HealthFit (iOS) → **Auto Export** → a folder the Mac reads (**iCloud Drive** is the natural bridge
  on the Mac; avoids Dropbox). Prefer a **summary CSV/JSON** (one row per workout: date, type,
  duration, calories, distance) over per-workout FIT files — far easier to parse.
- `healthfit.py`: read the export folder, parse recent workouts → normalised
  `{date, type, duration_min, …}`. Absent dir / parse error → `[]` (disabled), never crashes.
- **Consumption:** inject today's workouts into the **evening context** so the persona cross-checks
  against the day's commitments ("committed to strength; HealthFit shows a 32-min strength session ✓"
  / "no workout logged — did it slip?"). The LLM does the fuzzy match (commitment ↔ workout type)
  from context — no rigid matching code. The weekly reviewer reads the week's workouts too.

**Files.** `healthfit.py`; `config.py` (`HEALTHFIT_DIR`, optional); `bot.py` (inject today's workouts
into the evening context); `prompts/evening.md` (cross-check note); `prompts/weekly.md` (training view).

**Open — needs the user.** Finalize the parser against a **real HealthFit export sample**. So this slice
starts with the user configuring HealthFit Auto Export (summary CSV/JSON → an iCloud folder) and sharing
one file; then the parser is ~30 min. The iCloud path goes in `HEALTHFIT_DIR`.

**Done when.** A logged workout from HealthFit shows up in the evening cross-check and the weekly
training view, cleanly optional.

## 19. Strength cadence nudge + training-day hype (evening; uses HealthFit)

**✅ Implemented in v0.7.0.** Two evening-coach enhancements off the day's HealthFit data, both
grounded in objective outcome data (binding §2), both folded into the existing evening check-in (no
new push, no new schedule).

**Strength cadence nudge.** If the most recent strength session was **≥ `STRENGTH_NUDGE_DAYS` (3)**
days ago, the evening injects a "# Strength nudge" block so the contract steers *tomorrow's*
non-negotiable toward strength. The user's example: strength Sun → Mon/Tue/Wed idle → **Wed evening**
nudges for Thu (gap 3). "Last strength" = the **more recent** of HealthFit (`last_strength_date`,
type contains "strength") and the log (`store.last_done_strength_date`, a checked `- [x]` strength
commitment — the self-report fallback when HealthFit's off). No record in the lookback window →
nudge only if HealthFit is enabled (trust an objective absence; stay silent when we just lack data).
Generalises naturally to a **keystone-cadence** engine for other domains later (deep work, meals).

**Training-day hype.** If the day's HealthFit exercise totals **≥ `EXERCISE_HYPE_MINUTES` (120)**, OR
**any** strength session happened, the evening appends a hype directive to the workouts block — earned,
specific, data-grounded credit. Explicitly framed as honest credit for real effort, *not* inflated
praise, so it stays consistent with anti-sycophancy (the data verifies the effort; the design already
licenses "if they had a genuinely good day, say so plainly").

**Files.** `config.py` (`STRENGTH_NUDGE_DAYS`, `EXERCISE_HYPE_MINUTES`; 0 disables either);
`healthfit.py` (`last_strength_date`); `store.py` (`last_done_strength_date`); `bot.py`
(`_strength_status`, `_render_strength_nudge`, hype in `_render_evening_workouts`, `_evening_health`
bundle fetched off-thread at evening open, `strength` added to evening context);
`prompts/evening.md` (note on both blocks). Offline smoke covers the lookups; venv-verified the
Wed-gap-3 nudge + the 2h/strength hype end to end.

## 20. Keystone-cadence engine — generalise §19

**✅ Implemented in v0.8.0**, as designed below. `cadence.py` (`_gap_days` weekday rule +
`lapsed_keystones`); `config.KEYSTONES` table (strength gap 3; deep work gap 2, weekends
excluded); generalised `healthfit.last_type_date(match,…)` + `store.last_done_match_date(keywords,…)`;
`bot.py` renders a combined "# Cadence nudges" block (most-overdue first) and drops the
strength-specific helpers; `prompts/evening.md` note. Offline smoke covers the gap rule (calendar vs
weekday counting), the weekend nudge-suppression, multi-keystone ordering, and the drought path;
venv-verified the combined strength+deep work evening block. The training-day **hype** (§19) is unchanged.

**Goal.** Generalise the §19 strength nudge into a small **keystone-cadence engine**: a table of
keystone habits, each with its own max-gap and signal source, where the evening surfaces *whichever*
has lapsed. First two keystones: **strength** (gap 3, as today) and **deep work** (gap **2**,
**weekends excluded**). The payoff is object-permanence for habits — the executive-function failure mode is a
keystone silently dropping when its cue disappears; this resurfaces it before the drift compounds.

**Keystone definition (config-driven).** A list `config.KEYSTONES`, each entry:
```
{
  "name": "deep work",          # shown in the nudge
  "max_gap_days": 2,
  "exclude_weekends": true,          # weekends don't count toward the gap, and no nudge on Sat/Sun
  "healthfit_match": null,           # workout-type substring (objective source), or null
  "log_keywords": ["deep work", "writing", "project", "study", "focus"]
}
```
Strength entry = `{name:"strength", max_gap_days:3, exclude_weekends:false,
healthfit_match:"strength", log_keywords:["strength","lifting","weights","gym"]}` — i.e. §19's
behaviour, now just one row. (Keep `STRENGTH_NUDGE_DAYS` / config envs mapping onto it for
back-compat, or fold them in.) Default table = strength + deep work; editable. *Note:* a Python list in
`config.py` is cheapest; if no-code editing matters later, externalise to `state/keystones.json` or a
small markdown table — defer until asked (binding §1: don't balloon the build).

**The gap rule (this is the subtle part — implement exactly).**
`gap(last, today, exclude_weekends)` = count of dates `d` with `last < d <= today`, counting only
weekdays (`d.weekday() < 5`) when `exclude_weekends`. Equivalently, for non-excluded keystones this is
just `(today - last).days` (so strength is unchanged: Sun→Wed = 3).
A keystone **nudges** when: a last-done date is found **AND** `gap >= max_gap_days` **AND**
(`not exclude_weekends` **OR** `today` is a weekday). The final clause stops deep work nudges landing on a
Saturday/Sunday evening.
- *deep worked examples* (gap 2, weekends excluded): last deep work **Mon** → nudge **Wed** (Tue=1, Wed=2).
  Last deep work **Fri** → Sat/Sun don't count → nudge **Tue** (Mon=1, Tue=2). Last deep work **Fri**, today
  **Mon** → only Mon counts (=1) → no nudge. Skipped through the week, last deep work **Thu** → nudge **Mon**
  (Fri=1, Mon=2).

**"Last done" detection.** Most recent of: HealthFit (`healthfit.last_<match>_date`, generalise
`last_strength_date` to take a type substring) **and** the log (`store.last_done_match_date(keywords,
today, lookback)`, generalise `last_done_strength_date` to take a keyword list — a checked `- [x]`
commitment whose text contains any keyword). deep work is **log-only** (no objective source), so its
detection is the checked-commitment signal; note the keyword match is heuristic (it only scans
`- [x]` commitment lines, which keeps false-positives low) and the keyword list is tunable.

**Drought (no last-done in the lookback window).** Nudge on absence **only** when the keystone has an
*enabled objective source* (HealthFit) — we can trust "HealthFit recorded no strength in 3 weeks". A
**log-only** keystone (deep work) does **not** drought-nudge, because an empty window can just mean a short
log rather than a real gap (avoids false nagging early on). Found-date gap nudges still fire normally.

**Surfacing.** Replace §19's `_strength_status`/`_render_strength_nudge` with a generalised
`cadence.lapsed_keystones(today) -> [{name, gap, known}, …]` (new tiny `cadence.py` importing
`healthfit` + `store`, so `bot.py` doesn't grow). Fetch it off-thread in `_evening_health` alongside
workouts; stash in the evening context. Render a single **"# Cadence nudges"** block listing lapsed
keystones **most-overdue first**, e.g. "deep work — 2 days; strength — 4 days." The persona weaves
them into setting tomorrow's plan and **picks the single non-negotiable** (do NOT force multiple
non-negotiables — plans stay ≤3 with exactly one, binding §4); a second lapsed keystone can become a
discretionary item or just a mention. The training-day **hype** (§19) is independent and stays.

**Files.** `config.py` (`KEYSTONES` table); `cadence.py` (new — `lapsed_keystones`, the gap rule);
`healthfit.py` (generalise `last_strength_date` → `last_type_date(match, …)`); `store.py` (generalise
`last_done_strength_date` → `last_done_match_date(keywords, …)`); `bot.py` (call `cadence`, render the
combined block, drop the strength-specific helpers); `prompts/evening.md` (note: weave cadence nudges
into the plan, one non-negotiable). Offline smoke: the gap rule (weekday counting + weekend guard),
multi-keystone ordering, drought-only-when-objective.

**Done when.** A deep work gap of 2 weekdays nudges on a weekday evening (never on Sat/Sun), strength still
nudges at 3 calendar days, both can co-surface ranked, and the persona converts the top one into
tomorrow's non-negotiable without breaking the one-non-negotiable rule.

## 21. Quick-capture `/note` inbox

**✅ Implemented in v0.9.0**, as designed below. `/note <text>` captures (no text → list); `/notes`
lists; open notes live in `state/notes.json` (atomic, gitignored, monotonic `n<seq>` ids); the evening
injects an "# Open notes to triage" block; the `coach-data` block gained `notes_resolved` (ids
converted/dropped), pruned in `_finalize_evening` via `store.resolve_notes`; untouched notes persist.
Chose the **explicit-command** capture path (not free-text-when-idle). Offline smoke covers
add/load/resolve + `notes_resolved` parsing; venv-verified the triage render + resolve flow. (Plan
below.)

**Goal.** A frictionless **capture inbox** for the executive-function "out of sight, out of mind" problem: dump a
task/idea the instant it surfaces, and have the **next evening** resurface open notes for triage —
convert to a commitment, keep parked, or drop. Capture must be near-zero friction; triage is where
notes become action. Notes are a holding pen, **not** themselves commitments or history.

**Capture.** `/note <text>` → append to the inbox, reply a terse "📝 Noted." `/notes` (or `/note` with
no text) → list the current inbox with ages ("parked 3 days ago"). *Optional, decide at build:* treat
a free-text message sent when **no check-in is open** as an implicit note (max friction reduction) vs.
requiring the explicit command (less surprising; today such a message gets "no check-in open"). Lean
explicit-command first; the implicit path is a one-line follow-up if wanted. All gated to the user's chat.

**Storage.** `state/notes.json` (operational glue, gitignored, atomic writes like `current.json`):
`{"notes": [{"id": "n7", "text": "...", "created": iso, "day": "YYYY-MM-DD"}]}`. `id` = short
incrementing/uuid. Open notes only; resolved ones are removed on triage. (Notes deliberately stay out
of `logs/` — when a note becomes a commitment, the *commitment* is the logged record; dropped notes
are just discarded. Optionally append a one-line "captured → committed: X" to the day for traceability;
defer.)

**Resurfacing + triage.** At evening open, load open notes → inject a **"# Open notes to triage"**
context block. The evening persona, *after* the day's accounting and *while* setting tomorrow's plan,
raises them briefly: "You parked these — (1) email manager or mentor, (2) fix the data plot. Any into
tomorrow?" Each note → (a) convert to a commitment (it appears in `commitments` as normal), (b) keep
parked, or (c) drop. Mirror the `yesterday_done` pattern: the `coach-data` block gains
**`notes_resolved`** = list of note `id`s that were handled (converted **or** dropped); untouched notes
remain in the inbox for next evening (gentle, persistent — they nag until dealt with, which is the
point). `_finalize_evening` calls `store.resolve_notes(ids)` to prune them. Lenient validation
(unknown/empty ids ignored, never crashes).

**Files.** `store.py` (`add_note`, `load_notes`, `resolve_notes`, `render_notes_context` or render in
bot); `bot.py` (`/note` + `/notes` commands, inject open notes at evening open, prune resolved in
`_finalize_evening`); `coach.py` (`validate_evening_block` accepts `notes_resolved`); `prompts/
evening.md` (triage step); `.gitignore` already covers `state/`. Optional: a morning mention of a
stale, long-parked note.

**Done when.** `/note buy resistance bands` is captured instantly; the next evening lists it; choosing
to act converts it into a commitment (and clears it from the inbox) while an ignored note persists to
the following evening. Offline smoke: add/load/resolve round-trip; `notes_resolved` parsing.

**Why it fits the principles.** Pure scaffolding for working-memory/object-permanence; cheap (one JSON
file + two commands + an evening block field); and it makes itself less necessary as the habit of
capturing-then-triaging takes hold.

## 22. Implementation intentions — when/where cue on commitments

**✅ Implemented in v0.10.0.** Each evening commitment may carry an optional **`when`** string — its
when/where cue (an implementation intention, e.g. "after coffee, at the desk, single monitor"). Binding
a task to a concrete cue is a large follow-through lever, so the evening persona nudges for one on the
non-negotiable especially. Captured in the `coach-data` block (`coach.validate_evening_block`
normalises `when` → trimmed string or `None`), rendered into the log as an italic suffix
(`store.render_evening_entry`: `- [ ] … — *after coffee, at the desk*`), and carried in `active_plan`
to the morning. The morning context (`bot._render_morning_context`) surfaces it as `[cue: …]` and
instructs the persona to build the **first physical action + alarm timing** around it
(`prompts/morning.md`). The checkbox-flip still matches (the text is a substring of the cue line).
Files: `coach.py`, `store.py`, `bot.py`, `prompts/evening.md` (nudge + block schema),
`prompts/morning.md` (use). Offline smoke covers capture / render / flip-with-cue.

## 23. Weekly ASCII consistency calendar

**✅ Implemented in v0.11.0.** A tiny aligned grid appended to the weekly review — glanceable,
factual, dopaminergic without flattery. Covers the trailing `WEEKLY_CALENDAR_DAYS` (default **14**),
oldest→newest, with a weekday-initial header and rows of single-width glyphs (`✓` done · `·` gap/none ·
`✗` evening missed). Row 1 = **non-negotiable follow-through** (from the log: that day's
`**(non-negotiable)**` checkbox state, or `✗` for a missed evening); when HealthFit is enabled it adds
**strength** and **cycling** rows (✓ on days with a matching workout). `store.consistency_calendar`
builds it; `bot._post_calendar` sends it as a **separate Telegram `<pre>` message** (`ParseMode.HTML`)
so monospace alignment holds. **Deterministic, not LLM-drawn** (models mangle ASCII grids) — the weekly
persona is told a calendar is auto-appended and not to redraw it, though it may reference the pattern.
The weekly job fetches workouts over `max(7, calendar_days)` once and reuses the 7-day slice for the
training view. `0` disables. Offline smoke covers the marks + activity rows; venv-verified alignment.
Files: `config.py`, `store.py`, `bot.py`, `prompts/weekly.md`.

## 24. Circuit-breaker / reset mode

**✅ Implemented in v0.12.0.** Protective against the executive-function shame-spiral ("the day it makes a hard week
feel worse is the day they stop opening Telegram"). When a **bad streak** shows up in the trailing
`RESET_WINDOW_DAYS` (7), the **next** check-in (morning or evening) softens: drops the accounting and
all pressure, acknowledges the rough patch warmly and judgment-free, and offers a clean restart around
**one tiny win**. The user's call: trigger if **EITHER** signal crosses its threshold — `>= RESET_MISS_
THRESHOLD` (3) **missed evenings** in the window, **OR** a run of `>= RESET_SKIP_THRESHOLD` (3)
**consecutive missed non-negotiables** (most-recent-first; a completed one breaks the run, a no-plan
day is skipped). `store.reset_signal` (built on `_nn_class`) detects it — a soft heuristic, so a false
positive just means one extra gentle check-in. `bot._reset_signal` computes it at each check-in open
(stored in context); `_render_reset` injects an override block; in the **evening, reset suppresses the
cadence nudges** (don't pile keystone pressure on a slump). Both personas (`evening.md`, `morning.md`)
are told the reset block overrides their usual register. Either threshold `0` disables that signal.
Offline smoke covers trigger/no-trigger/disabled. Files: `config.py`, `store.py`, `bot.py`, both daily
prompts.

## 25. Multi-day sleep-debt signal

**✅ Implemented in v0.13.0.** Beyond the morning's existing one-night shrink, a rolling signal for
**consecutive short nights**. A night with `<= SLEEP_DEBT_HOURS` (**6.5**) of *actual* sleep is
"short"; when `>= SLEEP_DEBT_MIN_RUN` (**2**) stack up back to back, the morning shrinks to the one
non-negotiable with compassion and (only if natural) flags the accumulating deficit. **Duration only —
never bedtime/earliness** (deliberate deliberately late sleep schedule; binding). 6.5 chosen over 6.0 because Oura
measures actual sleep (so 6.5h actual ≈ ~7.5h in bed, already below target) and the run-requirement
filters noise, so a sensitive cut catches the user's real ~6.3h-night pattern without false alarms.
`store.sleep_history` reads `slept Xh` from the log's morning entries; `store.sleep_debt_run` counts the
current run (last night from the fetched/asked value + prior nights from the log); `summarize_week`
adds a "N short nights in a row" anchor line so the weekly can explain a slump. `bot._sleep_debt` →
context at morning open; `_render_sleep_debt` injects the block; `prompts/morning.md` defers to it.
`0` hours disables. Offline smoke covers the run logic + weekly line. Files: `config.py`, `store.py`,
`bot.py`, `prompts/morning.md`.

## 26. Timed-slot reminders (5-min-before)

**✅ Implemented in v0.14.0.** Extends the §22 cue: if the evening pins a specific clock time to a
commitment, the bot pings ~`REMINDER_LEAD_MINUTES` (**5**) before that slot tomorrow. The user's call:
**any** commitment with a time qualifies (non-negotiable, discretionary, or scheduled/external). The
commitment gains an optional structured **`at`** (24h `HH:MM`, distinct from the free-text `when`);
`coach._norm_hhmm` validates/zero-pads it. At evening finalize, `bot._set_commitment_reminders` computes
each fire time via `store.commitment_fire_at(set_on, at, lead)` (tomorrow's slot − lead, tz-aware),
**persists** it to `state/reminders.json` (`store.add_reminder`, monotonic ids) and schedules a
JobQueue `run_once`; `reminder_job` fires the ping ("⏰ 5 min to your 14:00 slot: …", incl. the `when`
cue) then `remove_reminder`s it. **Restart-resilient:** `_reschedule_reminders` at startup re-schedules
future reminders and drops past ones (a 5-min-before ping fired late is useless), self-cleaning the
file. `at` renders in the log (`⏰ HH:MM`) and surfaces in the morning context. `0` lead disables.
Same Mac-asleep caveat as the 23:00 ping (§13). Offline smoke covers validate/render/fire-time/
persistence; venv-verified live scheduling + restart re-schedule. Files: `config.py`, `.env.example`,
`coach.py`, `store.py`, `bot.py`, `prompts/evening.md`.

## Build log — per-file intent
*(Append each file's intent here immediately before writing it.)*

- **config.py** — single source of settings. Loads `.env` (lazily; no-op if `python-dotenv`
  absent so offline imports work), exposes secrets (token, chat id, key), models, paths, the
  logical-day boundary hour, check-in clock times (for later slices), the static evening opener,
  and `validate()` for fail-fast startup. Timezone is constructed lazily via `tz()` so importing
  config has no side effects (and doesn't require `tzdata` until actually used).
- **.env.example** — committed template; real `.env` is gitignored. Chat id left blank for the
  first-run bootstrap.

- **store.py** — all file I/O + the logical-day rule. `now()`/`logical_day()` (stamp = day a
  timestamp belongs to). Atomic state read/write (`load_state`/`save_state`/`reset_state`, temp +
  `os.replace`). Pure renderers (`render_evening_entry`, `render_transcript_entry`) kept separate
  from the append-only writers (`append_evening`, `append_missed`) so they unit-test without disk.
  Appends are monotonic in logical day → the active day's header is always last → writers use plain
  append mode (no mid-file insert; checkbox-flips in Slice 2 use a targeted edit instead).

- **coach.py** — the Claude layer (built with the `claude-api` skill). `reply()` is async
  (`AsyncAnthropic`, lazy-constructed/lazy-imported so the module imports without the package),
  resends `system` (persona, with `cache_control: ephemeral`) + the full `turns` each call, reads
  text via `b.type == "text"`. `extract_end_block()` pulls/parses the last `coach-data` fence (bad
  JSON → treated as no block, never crashes). `validate_evening_block()` is lenient: clamps energy
  1–10, drops empty commitments, guarantees exactly one non-negotiable. (Note: Sonnet 4.6's cache
  minimum is 2048 tokens, so a short persona won't actually cache — harmless.)

- **prompts/evening.md** — the evening "contract" persona (editable voice, loaded as the system
  prompt). Warm but grounded; licensed to name avoidance without inflating praise; brief (Telegram);
  facilitates human accountability where real stakes matter; keeps plans ≤3 with one non-negotiable.
  Ends — only when complete — with the exact `coach-data` JSON block the parser expects.

- **bot.py** — the single always-on process (Slice 1 scope only). `run_polling()` with handlers:
  `/start` (help + chat-id bootstrap), `/evening` (opens the check-in, sends the static opener — no
  API call on the send), `/done` (force-close fallback), and a text message handler. All gated to
  The user's chat id (bootstrap replies the id when unset). `_run_turn` runs the Claude call, rolls back
  The user turn on API error (keeps alternation), and finalizes on a valid `coach-data` block
  (writes log + transcript with the opener prepended, then resets state). No JobQueue/morning/
  backstop/weekly yet. `main()` calls `config.validate()` first (fail-fast on missing secrets).

- **requirements.txt / .gitignore / README.md** — project scaffolding. requirements pins
  `python-telegram-bot[job-queue]`, `anthropic`, `python-dotenv`, and `tzdata` (IANA tz db — needed
  on Windows). .gitignore excludes `.env`, `logs/`, `transcripts/`, `state/`, `venv/`, caches, and
  the local `_smoke_offline.py`. README covers setup, first-run chat-id bootstrap, usage, Mac deploy.
- **_smoke_offline.py** — local dev aid (gitignored): syntax-checks every module and exercises the
  pure render/parse/logical-day logic with no network or secrets.

- **Slice 2 — scheduled evening loop (bot.py + launchd).** Added JobQueue jobs to `bot.py`:
  `evening_ping_job` (23:00 — self-heal a stale prior-day evening, then open + send the opener, exit),
  `evening_backstop_job` (02:00 nudge), `evening_miss_job` (02:45 log-miss + clear state). `/evening`
  and the ping share `_open_evening`; `_schedule()` wires tz-aware `run_daily` times. Verified
  against live PTB 22.7 / APScheduler 3.11.2 — next ping resolves to 23:00 your configured timezone. Added
  `deploy/com.coach-bot.plist` (launchd RunAtLoad + KeepAlive) + README deploy steps; `*.log` ignored.

- **Slice 3 — morning loop + optional Oura (v0.3.0).** `prompts/morning.md` (activation persona);
  `health.py` (Oura OAuth2 sleep+readiness, single-use token rotation persisted to `state/`, graceful
  `None`); `oura_auth.py` (one-time token helper); `config.py`/`.env.example` (optional Oura vars);
  `coach.py` (generalised `extract_block` + `validate_morning_block`); `store.py` (`render/append_morning`,
  `active_plan` carry-through); `bot.py` (`/morning`, morning turn handler, templated context-aware opener,
  13:00 backstop, generalised stale self-heal, `active_plan` at evening finalize). Smoke 28/28; all
  modules import in the venv. Exact Oura field names to confirm on first live run.

- **§16 checkbox-flip (v0.4.0).** `coach.py` (`yesterday_done` → bool list); `store.py`
  (`flip_commitments` + `_atomic_write`); `prompts/evening.md` (review step + populate
  `yesterday_done`); `bot.py` (`review_plan` context at evening open, injected via
  `_render_evening_review`, `flip_commitments` at `_finalize_evening`). Offline smoke 32/32; venv
  import clean. Live two-day cycle pending to confirm end-to-end.

- **§17 weekly reviewer (v0.5.0).** `prompts/weekly.md` (the blunt-but-caring persona — honest,
  thorough, grounded in the follow-through data; mood/sleep read to calibrate, never as ammunition;
  ends in 1–2 small levers; the editable centrepiece). `store.py` (`read_recent_days(7)` spanning the
  month boundary + `summarize_week` computed anchor — checkbox follow-through, non-negotiable hit rate,
  mean energy, missed check-ins). `coach.py` (`reply()` gains optional `max_tokens`). `config.py`
  (`WEEKLY_REVIEW=22:55`, `WEEKLY_REVIEW_DAY=0`, `MAX_TOKENS_WEEKLY=2000`). `bot.py` (`_post_weekly`
  core, `weekly_review_job` Sunday schedule via `run_daily(days=(0,))`, `/weekly` manual trigger,
  `_send_chunks` for the 4096 cap). One-way — no state machine/transcript. README refreshed; stale
  `*.tmp.*` editor artifacts deleted. Offline smoke 40/40; all modules import in the venv. Pending: a
  first live `/weekly` to calibrate tone.

- **§17 refinements (v0.5.1).** `prompts/morning.md` + `prompts/evening.md` now ask whether the
  **morning/evening routine** is done (light touch — morning keeps it from stalling launch; evening
  folds it into the accounting). `store.summarize_week` adds the week's **mean sleep duration + mean
  sleep score** to the anchor (parsed from morning entries; only when data exists), surfaced by
  `prompts/weekly.md`. The weekly review's voice is allowed to develop properly (the user reads it on
  desktop, not a phone) and `MAX_TOKENS_WEEKLY` → 2500. Offline smoke 42/42.

- **Routine tracking (v0.5.2).** Made the routine question trackable end-to-end. Both daily end-blocks
  gain an optional `routine_done` bool (`coach.validate_morning_block` / `validate_evening_block`,
  normalised to True/False/None — `None`/absent when it never came up, so it's never miscounted).
  Rendered into the log as a parseable token (`morning routine: done|skipped` on the morning line;
  `evening routine: done|skipped` on the evening header) by `store.render_*_entry`.
  `store.summarize_week` counts adherence (`morning routine X/Y`, `evening routine X/Y`) into the
  weekly anchor, and `prompts/weekly.md` reports it (routines framed as the keystone habits — erosion
  there usually precedes the bigger slides). **Design note:** adherence is **self-reported at
  check-in time** (the evening routine often happens after the 23:00 check-in, so `routine_done`
  records done-or-firmly-committed, not a post-hoc verification) — chosen over a second review cycle
  to keep it cheap (binding §1). Offline smoke 50/50.

- **§18 HealthFit workouts (v0.6.0).** `healthfit.py` (new) — filename-driven workout reader
  (`enabled`, `_parse_name`, `_enrich_csv`, `workouts_in_range`, `workouts_on`, `describe`); reads
  date/time/type/source from `YYYY-MM-DD-HHMMSS-<Type>-<App>.{csv,fit}`, enriches CSVs with
  duration + avg HR, dedups csv/fit pairs (CSV wins). `config.py`/`.env.example` (optional
  `HEALTHFIT_DIR`). `bot.py` — fetch today's workouts off-thread at evening open (manual + 23:00
  ping), inject via `_render_evening_workouts`; fetch the week's workouts into the weekly payload;
  startup log shows HealthFit on/off. `prompts/evening.md` (cross-check note) + `prompts/weekly.md`
  (training-consistency view). Optional/graceful (absent dir → `[]`). Verified on the user's real export
  folder + offline smoke 60/60.

- **Oura staleness guard (v0.9.1).** `config.OURA_FRESHNESS_HOURS` (18); `health.py` (`_parse_dt` +
  freshness check in `_normalise` on the night's `bedtime_end`, returns `None` when stale so the
  morning asks manually; fails open on a missing timestamp; `fetch_oura_sleep` passes `now`/threshold).
  Freshness-based (not date-convention), confirmed against a 05:50 synced morning. Offline smoke 96/96.

- **Opener variation (v0.6.1).** Editable opener pools `prompts/evening_openers.md` +
  `prompts/morning_openers.md` (`---`-separated variants, leading `#` comments ignored; morning
  variants keep `{sleep}`/`{plan}` placeholders). `store.read_variants` parses them;
  `bot._pick_evening_opener` / `_morning_opener` random-pick one (fall back to the built-in line if
  the file's absent/malformed). The chosen evening opener is stored in `state["opener"]` (sent + used
  for transcript fidelity, mirroring the morning). **One canonical persona kept** per check-in — only
  the opening line varies (binding §1: don't fragment the rationale-bearing prompt). Offline smoke
  64/64. Note: personas + opener pools are all editable live (read fresh each turn, no restart).

- **§19 strength cadence nudge + training-day hype (v0.7.0).** `config.py`
  (`STRENGTH_NUDGE_DAYS=3`, `EXERCISE_HYPE_MINUTES=120`); `healthfit.last_strength_date`;
  `store.last_done_strength_date` (log fallback, keyword-matched checked commitment); `bot.py`
  `_strength_status` (HealthFit ⊔ log, most-recent; drought→nudge only if HealthFit trusted) +
  `_render_strength_nudge` + hype in `_render_evening_workouts` (≥120 min total OR any strength) +
  `_evening_health` bundle off-thread + `strength` in evening context; `prompts/evening.md` note.
  Both fold into the evening (no new schedule/push). Offline smoke 70/70; venv-verified the user's
  Wed-gap-3 nudge and the 2h/strength hype.

- **§20 keystone-cadence engine (v0.8.0).** New `cadence.py` (`_gap_days` weekday/weekend rule +
  `lapsed_keystones`, importing `healthfit` + `store`, no Telegram → offline-testable). `config.py`
  `KEYSTONES` list (strength gap 3; deep work gap 2, weekends excluded; `COACH_PHD_NUDGE_DAYS`).
  Generalised `healthfit.last_strength_date`→`last_type_date(match,…)` and
  `store.last_done_strength_date`→`last_done_match_date(keywords,…)`. `bot.py`: dropped
  `_strength_status`/`_render_strength_nudge`, added `_render_cadence_nudges` (combined block,
  most-overdue first), `_evening_health` now returns lapsed keystones, evening context key
  `strength`→`cadence`. `prompts/evening.md` cadence note. Offline smoke 80/80; venv-verified the
  strength+deep work combined nudge. Hype (§19) untouched.

- **§21 quick-capture /note inbox (v0.9.0).** `config.NOTES_FILE` (`state/notes.json`); `store.py`
  (`add_note`/`load_notes`/`resolve_notes` + atomic `_save_notes_doc`, monotonic `seq` ids);
  `coach.py` (`validate_evening_block` → `notes_resolved` str-list); `bot.py` (`/note` + `/notes`
  commands, `_render_notes` triage block, `notes` in evening context at open, `resolve_notes` at
  `_finalize_evening`, `/note` in `/start` help, `date` added to imports); `prompts/evening.md`
  (triage step + `notes_resolved` in the block). Capture = explicit command (not free-text-when-idle).
  Offline smoke 92/92; venv-verified triage render + resolve. State-only (notes never enter `logs/`).

- **§22 implementation intentions (v0.10.0).** Optional `when` cue per commitment: `coach.py`
  (capture in `validate_evening_block`), `store.py` (italic cue suffix in `render_evening_entry`),
  `bot.py` (`[cue: …]` + instruction in `_render_morning_context`), `prompts/evening.md` (nudge for a
  cue + `when` in the block schema), `prompts/morning.md` (build first action + alarm around the cue).
  Offline smoke 97/97.

- **§23 weekly consistency calendar (v0.11.0).** `config.WEEKLY_CALENDAR_DAYS` (14);
  `store.consistency_calendar` + `_nn_mark` (aligned ASCII grid: non-negotiable row from the log +
  optional activity rows); `bot.py` (`_post_calendar` sends a `<pre>`/HTML message after the review,
  widened the weekly workout fetch to `max(7, calendar_days)`, `ParseMode` import); `prompts/weekly.md`
  (don't redraw — it's auto-appended). Deterministic, not LLM-drawn. Offline smoke 100/100.

- **§24 circuit-breaker / reset mode (v0.12.0).** `config.py` (`RESET_WINDOW_DAYS`,
  `RESET_MISS_THRESHOLD`, `RESET_SKIP_THRESHOLD`); `store.reset_signal` + `_nn_class` (refactored
  `_nn_mark` onto it); `bot.py` (`_reset_signal` at morning+evening open → context, `_render_reset`
  override block, evening **suppresses cadence nudges** when reset is active); `prompts/evening.md` +
  `prompts/morning.md` (reset overrides the usual register). Trigger = 3 missed evenings OR 3 missed
  non-negotiables in a row (either), 7-day window — the user's call. Offline smoke 105/105.

- **§25 multi-day sleep-debt signal (v0.13.0).** `config.py` (`SLEEP_DEBT_HOURS` 6.5,
  `SLEEP_DEBT_MIN_RUN` 2); `store.sleep_history` + `store.sleep_debt_run` (run of consecutive short
  nights from the log + last night) + a short-night-run line in `summarize_week`; `bot.py`
  (`_sleep_debt` at morning open → context, `_render_sleep_debt` block in the morning turn);
  `prompts/morning.md` (shrink the ask; duration only, never earliness). Offline smoke 110/110.

- **§26 timed-slot reminders (v0.14.0).** `config.py`/`.env.example` (`REMINDER_LEAD_MINUTES` 5,
  `REMINDERS_FILE`); `coach._norm_hhmm` + `at` per commitment; `store.py` (reminders persistence
  `load`/`save`/`add`/`remove_reminder`, `commitment_fire_at`, `at` in the log render, `time as dtime`
  import); `bot.py` (`_set_commitment_reminders` at finalize, `at` in morning context);
  `prompts/evening.md` (capture `at` + block schema). Persisted. **Note:** the original one-shot delivery
  (`run_once`/`reminder_job`/`_schedule_reminder`/`_reschedule_reminders`) was replaced in §27 — see below.

- **§27 reminder sweep — reliability fix (v1.1.0).** *Why:* the §26 one-shot reminder silently failed in
  the field (the user's 11:25 ping never fired). Root cause: APScheduler's `misfire_grace_time` defaults to
  **1 second**, so a far-future `run_once` is dropped permanently if the event loop isn't free within 1s
  of the fire instant — and because a *sleep/blip* isn't a *restart*, the persist-and-reschedule safety
  net never re-ran. Forensics ruled out user error (the `at` was captured + persisted correctly), the
  duplicate process (a benign venv launcher redirector — one real bot), machine sleep (set to never
  sleep), and Python 3.14 (`run_once` fires fine in isolation). *Fix:* deliver reminders by a **frequent
  sweep** of the persisted file instead of an in-memory timer. `store.due_reminders(now, lead)` partitions
  pending reminders into `fire` (due and still before the slot: `fire_at ≤ now < fire_at+lead`) and `drop`
  (past-slot/garbage); `bot.reminder_sweep_job` (registered `run_repeating` every `REMINDER_SWEEP_SECONDS`
  = 30) sends + removes the due ones, drops stale ones, and stays silent while snoozed. The file is the
  single source of truth, so a misfire/restart/brief-sleep can't lose a reminder — the next tick catches
  it. Removed the `_job_queue` global and all one-shot machinery. `config.py` (`REMINDER_SWEEP_SECONDS`).

- **§28 honest streaks (v1.1.0).** `store.streaks(today, lookback)` — current + longest run of
  consecutive **done** non-negotiables over a 30-day window (a not-done/missed day breaks it; a
  no-plan/rest day is neutral, matching `reset_signal`'s run rule, so a sick day doesn't punish a streak).
  Surfaced as exact figures appended to the weekly anchor in `bot._post_weekly`; `prompts/weekly.md` is
  told to name a *real* streak as earned credit but never dress up a 1–2 day number (anti-sycophancy,
  binding). `config.STREAK_LOOKBACK_DAYS`.

- **§29 weekly memory (v1.1.0).** The weekly reviewer reads the prior week's review so it can track
  patterns across weeks (escalate a repeat, credit an improvement). `store.save_weekly_review(today, text)`
  archives each posted review under a dated header in `state/weekly_archive.md`; `store.last_weekly_review(before)`
  returns the most recent strictly-prior one (a same-day re-run reads the genuinely prior week, not itself).
  `bot._post_weekly` injects it as a "Last week's review" block and saves after posting; `prompts/weekly.md`
  gets a "Continuity across weeks" section (use it for trajectory ONLY — don't restate it).
  `config.WEEKLY_ARCHIVE_FILE`.

- **§30 snooze / rest days (v1.1.0).** `/snooze [N]` (default today; `/snooze off` resumes) silences the
  bot for sick/rest/travel days: the evening ping, both evening backstops, the morning backstop, and the
  weekly all early-return while snoozed, and the reminder sweep drops without pinging. Crucially the
  02:45 miss-logger is suppressed, so a snoozed day produces **no** log entry → classified `none` →
  neutral for reset mode and streaks (illness never counts as a miss or breaks a run). `store.py`
  (`snooze.json`: `set_snooze`/`clear_snooze`/`is_snoozed`/`snooze_until`/`was_snoozed`/`snoozed_days_in` —
  with a rest-day history so the weekly can acknowledge "N rest days, legitimately off"); `bot.snooze_cmd`
  + guards on every scheduled job; `bot._post_weekly` adds the rest-day count to the anchor;
  `prompts/weekly.md` told to treat snoozed days as recovery, not failure. `config.SNOOZE_MAX_DAYS`
  (caps a typo'd `/snooze 300`). Offline smoke **137/137**; venv-verified sweep fire/drop, snooze
  suppression, and job registration.

- **§31 external accountability (v1.2.0).** `/accountability [who]` drafts a short, honest, first-person
  status message from the trailing week of the log for the user to copy-paste and send to a real person —
  the direct expression of the binding "bot is weak as a consequence → facilitate HUMAN accountability"
  principle (§2). Built as a one-way generation mirroring the weekly: `bot.accountability_cmd` (parses an
  optional recipient/context arg like `/note`) → `bot._post_accountability`, which reads
  `store.read_recent_days(ACCOUNTABILITY_DAYS)` and anchors the prompt with the same `store.summarize_week`
  exact-numbers line the weekly uses — so an inflated "great week" over a slipped week is structurally
  resisted (the model is handed the real follow-through figures and told not to inflate them). Uses the
  **weekly (Opus) model**: calibrating an honest, non-grovelling external status is the same judgement
  job as the blunt weekly, and the call is short + on-demand + rare, so cost stays negligible. The draft
  is sent as its own message (clean copy-paste) after a one-line framing that reiterates "I'm not the
  consequence — a real person is". Works while snoozed (manual, like `/weekly`). New `prompts/accountability.md`
  persona (output is *only* the message; honesty over inflation is the one rule; recipient hint shapes
  manager or mentor-vs-friend tone); `config.ACCOUNTABILITY_DAYS` (7) + `MAX_TOKENS_ACCOUNTABILITY` (700); reuses
  existing store reads (no new storage parts — keeps surface minimal). No bug-prone scheduling: it's a
  pure command path.

- **Voice: more emoji (v0.9.2).** Tasteful emoji across the three personas (calibrated by register —
  liberal morning, moderate evening, sparing weekly so it never softens a hard number), the two
  completion confirmations (`✅ Logged` / `🚀 Launched`), and a light touch on the opener pools.

<!-- build-log -->

## Appendix — idea backlog (executive-function-oriented)

From a brainstorm, organised by the executive-function gap each targets, kept against the binding
principles (make-itself-unnecessary, anti-sycophancy, accountability asymmetry, stay cheap). **Done**
items have moved into numbered sections; the rest are candidates, not commitments.

- **Object permanence ("out of sight, out of mind").** ✅ Keystone-cadence engine (§20); ✅ quick-capture
  `/note` inbox (§21).
- **Task initiation (core bottleneck).** ✅ Implementation intentions — when/where cue (§22); ✅ **timed
  slot reminder** (§26) — `at` time on a commitment, ping before it tomorrow; ✅ delivery made reliable
  via the sweep (§27). *Candidate:* one-shot "are you at the start line?" check ~20 min after a morning
  launch — exactly ONE nudge, easily muted (risk: becomes the chasing behaviour the design avoids; tune
  carefully).
- **Reward / novelty / dopamine.** ✅ Opener variation (pools); ✅ tiny ASCII consistency calendar in the
  weekly (§23); ✅ **honest streaks** in the weekly (§28) — factual current/longest run only ("🔥 crushing
  it" remains forbidden sycophancy).
- **Emotional regulation / RSD.** ✅ **circuit-breaker / reset mode** (§24) — bad-streak detection softens
  the next contact into a clean reset + one tiny win; ✅ **snooze / rest days** (§30) — `/snooze` for
  sick/travel so a deliberate break is never punished as a miss.
- **Sleep / circadian.** ✅ **multi-day sleep-debt signal** (§25) — morning shrinks the ask, weekly
  explains a slump. **Duration/regularity only, never earliness** (deliberate deliberately late sleep schedule).
- **Continuity / memory.** ✅ **week-over-week memory** (§29) — the weekly reads the prior review to track
  patterns, escalate repeats, and credit improvements.
- **External accountability (real teeth).** ✅ **`/accountability [who]`** (§31) — drafts a short, honest
  first-person status from the log for the user to copy-paste and send to a manager or mentor/friend.

## Appendix — next-feature candidates (from the v1.0.0 review, with rationale)

The user asked (2026-06-04) to record the forward-looking ideas with their reasoning. Ordered by how well
they serve the binding mission (task initiation + honest accountability) against the cost of added
parts. None are commitments — they earn their place through real use, and **make-itself-unnecessary**
means the bar for adding surface is high.

- **`/accountability` draft command** *(highest-value, most on-philosophy)* — ✅ **BUILT v1.2.0 (§31).**
  On demand, drafts a short honest first-person status from the log to a friend or manager or mentor, to
  copy-paste and send. *Rationale:* leans directly *into* the "I am weak as a source of consequence →
  route to human accountability" principle rather than around it. The one feature that adds real teeth
  without the bot pretending to be the stakes. Built as a one-way generation (Opus, grounded in the
  same exact-numbers anchor as the weekly so the draft can't inflate the week); optional `[who]` shapes
  tone. Effort proved low, as predicted (one command + one prompt, reusing the weekly's log reads).
- **One-shot "are you at the start line?" check** *(targets initiation exactly).* A single optional mid-day
  ping on a day the non-negotiable hasn't been touched — "still planning to start X?" *Rationale:* hits the
  core bottleneck (getting started), but is the riskiest idea here: a recurring nudge can train the
  ignore-reflex it's meant to defeat. Must be exactly one ping, easily muted, and frequency-capped. Build
  only if the daily loop alone proves insufficient.
- **Trend view / `/stats`** *(longitudinal companion to the calendar).* A compact ASCII trend of
  follow-through %, energy, and sleep over 4–8 weeks. *Rationale:* the weekly's single-week window can miss
  slow drift; a multi-week trend makes it visible. Honest by construction (it's just the numbers). Watch
  for dashboard-creep — keep it one glanceable block, never a stats console (an explicit "NOT building"
  trap below). Effort: medium.
- **Eating loop** *(closes a stated-scope gap).* Eating is named in the mission (deep work/training/sleep/eating)
  but barely touched. *Rationale:* even a light evening "did you eat like someone training hard today?"
  would cover it; worth scoping deliberately rather than improvising. Effort: medium; design carefully so
  it doesn't bloat the evening contract.
- **Weekly digest to email** *(durable record off Telegram).* Since the user reads on desktop, optionally email
  the Sunday review. *Rationale:* a lasting archive outside the chat; low-risk. The §29 archive already
  persists reviews to disk, so this is mostly a delivery add. Effort: low-medium.
- **Reminder robustness — small catch-up grace (DONE in spirit via §27).** The sweep already tolerates
  brief sleeps/misfires. If ever needed, the sweep window could widen slightly, but a "5-min-before" ping
  is useless once the slot passes, so the current "fire only before the slot" bound is the right cap.

**Deliberately NOT building (executive-function traps):** frequent timed nudges / pomodoro pings (trains the
ignore-reflex); points/badges/levels gamification (drifts into sycophancy); a big stats dashboard (a
five-star way of not doing their main project); voice-note transcription / calendar sync (infra creep).

**Remaining queued, in order:** ASCII calendar (#2) → circuit-breaker reset (#3) → sleep-debt signal (#4).