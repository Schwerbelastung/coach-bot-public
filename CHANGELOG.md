# Changelog

All notable changes to coach-bot. Newest first.
See `DESIGN.md` for the design and "where to pick up".

**Versioning (deliberately fine-grained):**
- **PATCH** (`v0.0.X` / `v1.0.X`) — one substantive file change (a new file, or a significant edit to one).
- **MINOR** (`v0.X.0` / `v1.X.0`) — a build slice / feature completed and verified end-to-end.
- `v1.0.0` — first full release: the whole designed system (§1–18) plus enhancements (§19–§26),
  verified end-to-end and ready to run live.

Each entry: `version — date — file(s)` then *what* and *why*.

---

<!-- changelog-top: newest entries go directly below this line -->

## v1.3.0 — 2026-06-04 — generic templates + externalized personalization (publishable)
- The tracked files are now **generic templates** so the repo can be made public; the personal voice and
  habits move into `.env` plus a gitignored `personal-backup/` (a full local mirror of the personal
  version of every file, kept in sync via the user's own backup).
- New overrides: **`COACH_PROMPT_DIR`** reads personas from a private folder (e.g. `personal-backup/prompts`)
  instead of the tracked generic `prompts/`; **`COACH_KEYSTONES`** is a JSON override for the keystone
  list. The keystone-days env is now `COACH_DEEPWORK_NUDGE_DAYS` (was the project-specific name). Default
  timezone is now **`UTC`** (set `COACH_TIMEZONE`); default keystones are generic (`strength` + `deep work`).
- Stopped tracking `.claude/`; gitignored `personal-backup/` + `.claude/`. README gains a **Personalizing
  & publishing** section (incl. the publish-as-fresh-repo-without-history note). Personas, DESIGN, and this
  changelog rewritten to a neutral third person. Offline smoke **141/141**; all modules import.

## v1.2.1 — 2026-06-04 — `/start` help text lists all commands
- The `/start` help blurb was stale — it never gained `/snooze` (v1.1.0) or `/accountability` (v1.2.0).
  Added both lines so the command list a new/returning user sees is complete. (Noticed during the Mac
  deploy: `/start` only showed evening/morning/note/weekly/done.)

## v1.2.0 — 2026-06-04 — external accountability draft (`/accountability`)
- **§31 — `/accountability [who]`: route the stakes to a human.** New on-demand command that drafts a
  short, **honest** first-person status message from the trailing week of the log, for the user to
  copy-paste and send to a manager, mentor, or friend. Leans directly into the binding "the bot is weak as a
  source of consequence → facilitate human accountability" principle (DESIGN §2) instead of around it —
  the one feature that adds real teeth without the bot pretending to *be* the stakes.
- One-way generation like the weekly (no state machine, no transcript). Reuses `store.read_recent_days`
  + `store.summarize_week` as the exact-numbers anchor, so the draft can't quietly inflate the week.
  Uses the weekly (Opus) model — calibrating an honest, non-grovelling external status is the same
  judgement job as the blunt weekly — with a short `MAX_TOKENS_ACCOUNTABILITY` (it's a message, not a
  report). Optional argument names the recipient and shapes tone (manager or mentor → professional
  status; friend → warmer check-in). Works while snoozed (manual, like `/weekly`).
- New: `prompts/accountability.md` persona; `config.ACCOUNTABILITY_DAYS` (7) + `MAX_TOKENS_ACCOUNTABILITY`
  (700); `bot.accountability_cmd` + `bot._post_accountability`; `.env.example` overrides.

## v1.1.0 — 2026-06-04 — reminder reliability fix + honest streaks, weekly memory, snooze
- **§27 — fixed a real field failure: a timed reminder silently never fired.** Root cause: the §26
  reminder used a far-future APScheduler `run_once`, whose `misfire_grace_time` defaults to **1 second** —
  so any momentary event-loop delay at the fire instant drops the job permanently, and because a brief
  sleep/blip isn't a restart, the persist-and-reschedule safety net never re-runs. Forensics ruled out
  user error (the `at` was captured + persisted correctly), the apparent "two processes" (a benign venv
  launcher redirector — one real bot), machine sleep (set to never sleep), and Python 3.14 (`run_once`
  fires fine in isolation). **Fix:** deliver reminders by a frequent **sweep** of the persisted file, not
  a one-shot timer. `store.due_reminders(now, lead)` returns the reminders due *and still before their
  slot*; `bot.reminder_sweep_job` (`run_repeating` every `REMINDER_SWEEP_SECONDS`=30) sends + removes
  them and discards stale ones. The file is the source of truth, so a misfire/restart/brief-sleep can no
  longer lose a ping. Removed all one-shot machinery (`_job_queue`, `reminder_job`, `_schedule_reminder`,
  `_reschedule_reminders`).
- **§28 — honest streaks in the weekly.** `store.streaks` computes the current + longest run of completed
  non-negotiables over 30 days (a miss breaks it; a no-plan/rest day is neutral, so a sick day doesn't
  punish a run). Fed to the weekly as exact figures; the reviewer names a *real* streak as earned credit
  but is barred from inflating a 1–2 day number (anti-sycophancy holds). `COACH_STREAK_LOOKBACK_DAYS`.
- **§29 — week-over-week memory.** The weekly reviewer now reads the *prior* week's review and tracks
  patterns across weeks: it escalates a repeat ("third week running") and credits a genuine improvement,
  without restating old advice. Reviews are archived to `state/weekly_archive.md`
  (`store.save_weekly_review` / `last_weekly_review`).
- **§30 — snooze / rest days.** `/snooze [N]` (default today; `/snooze off` resumes) silences the bot for
  sick/travel/rest days — no pings, no backstops, no weekly. Crucially those days are **not** logged as
  misses, so they don't feed reset mode or break a streak; the weekly later acknowledges them as
  legitimate recovery. `COACH_SNOOZE_MAX_DAYS` caps a typo'd `/snooze 300`.
- Offline smoke **137/137**; venv-verified sweep fire/drop, snooze suppression, and job registration.

## v1.0.0 — 2026-06-03 — first full release
- **The complete coach.** Everything in the original design plus the approved executive-function enhancements is
  built, verified (offline smoke **120/120**, all modules import in the venv), and tagged. No
  outstanding code items — from here, changes are refinements against real use.
- **Daily loop:** evening "contract" (honest accounting + ranked ≤3 plan, one non-negotiable) →
  next-evening follow-through flip (`- [ ]` → `- [x]`) → morning activation (Oura-aware opener +
  launch ritual). Backstops at 02:00/02:45 (evening) and 13:00 (morning).
- **Weekly reviewer:** the blunt Opus pass every Sunday evening (and on `/weekly`), grounded in
  follow-through, routine adherence, sleep duration/score, and workouts, with an auto-appended ASCII
  consistency calendar.
- **Signals & integrations:** keystone-cadence nudges (strength, deep work), earned hype on real training
  days, reset mode for rough patches, multi-day sleep-debt signal (duration only), `/note` inbox,
  implementation-intention cues, and timed-slot reminders (5-min-before ping). Optional Oura sleep
  and HealthFit workouts degrade gracefully when unconfigured.
- **Bones:** single supervised `run_polling()` process; markdown `logs/` as source of truth; logical-day
  rule; editable personas + rotating opener pools (read fresh each turn). See `DESIGN.md` for the
  binding rationale behind the counterintuitive calls (anti-sycophancy, sleep-by-duration-not-earliness,
  ≤3 plan, make-itself-unnecessary).

## v0.14.0 — 2026-06-03 — §26: timed-slot reminders (5-min-before)
- **Pin a clock time to a commitment and get a Telegram nudge before it.** If the evening sets *any*
  commitment with a specific time (e.g. "at 14:00"), the bot pings **`REMINDER_LEAD_MINUTES` (5)**
  minutes before that slot tomorrow: "⏰ 5 min to your 14:00 slot: 1h deep work — at the desk".
- Commitments gain an optional structured **`at`** (24h `HH:MM`, validated/zero-padded by
  `coach._norm_hhmm`, distinct from the free-text `when`). It renders in the log (`⏰ HH:MM`) and shows
  up in the morning context. The evening persona only sets it for a real time slot.
- **Persisted + restart-resilient:** each reminder is written to `state/reminders.json` and scheduled as
  a JobQueue `run_once`; `_reschedule_reminders` on startup restores future ones and drops any whose
  time has passed (a 5-min-before ping fired late is useless). Same Mac-asleep caveat as the 23:00 ping.
- `store.commitment_fire_at` computes tomorrow's slot − lead (tz-aware); `COACH_REMINDER_LEAD_MINUTES=0`
  disables. Offline smoke **120/120**; venv-verified live scheduling + restart re-schedule.

## v0.13.0 — 2026-06-03 — §25: multi-day sleep-debt signal
- **Catches accumulating sleep debt, not just one bad night.** A night with **≤6.5h** of *actual* sleep
  is "short"; when **2+** stack up back to back, the morning shrinks the ask to the one non-negotiable
  (with compassion) and gently flags that the short nights are piling up. **Duration only — never
  bedtime or "sleep earlier"** (deliberate deliberately late sleep schedule; binding).
- 6.5h chosen over 6.0: Oura measures *actual* sleep (6.5h actual ≈ ~7.5h in bed, already below
  target), and the run-requirement filters noise, so a sensitive cut catches the real ~6.3h-night
  pattern without false alarms.
- `store.sleep_history` reads `slept Xh` from morning entries; `store.sleep_debt_run` counts the current
  run (last night from Oura/self-report + prior nights from the log); `summarize_week` adds a "N short
  nights in a row" line so the weekly can explain a slump. `bot._sleep_debt` → morning context;
  `_render_sleep_debt` injects the block. `COACH_SLEEP_DEBT_HOURS=0` disables. Offline smoke **110/110**.

## v0.12.0 — 2026-06-03 — §24: circuit-breaker / reset mode
- **When a bad streak shows up, the next check-in softens.** If the trailing 7 days hold **≥3 missed
  evenings** OR **≥3 missed non-negotiables in a row** (either signal — the user's call), the morning/evening
  drops the accounting and all pressure, acknowledges the rough patch warmly and judgment-free, and
  offers a clean restart around **one tiny win**. Protective against the executive-function shame-spiral ("the day it
  makes a hard week feel worse is the day they stop opening Telegram").
- `store.reset_signal` (built on a new `_nn_class`) does the detection — a soft heuristic, so a false
  positive just means one extra gentle check-in. `bot._reset_signal` runs it at each check-in open;
  `_render_reset` injects an override block, and in the **evening it suppresses the cadence nudges**
  (don't pile keystone pressure on a slump). Both daily personas defer to it.
- Tunable via `COACH_RESET_WINDOW_DAYS` / `_MISS_THRESHOLD` / `_SKIP_THRESHOLD` (a threshold of 0
  disables that signal). Offline smoke **105/105** (trigger / no-trigger / disabled).

## v0.11.0 — 2026-06-03 — §23: weekly ASCII consistency calendar
- **A tiny consistency grid is now appended to the weekly review** — glanceable and factual, not
  flattery. Covers the trailing `WEEKLY_CALENDAR_DAYS` (default 14), oldest→newest, with a weekday
  header and rows of `✓` done / `·` gap / `✗` missed-evening. Row 1 is **non-negotiable follow-through**
  (from the log); with HealthFit on it adds **strength** and **cycling** rows.
- **Deterministic, not LLM-drawn** (models mangle ASCII): `store.consistency_calendar` builds it and
  `bot._post_calendar` sends it as a separate Telegram `<pre>`/HTML message so monospace alignment
  holds. The weekly persona is told it's auto-appended and not to redraw it.
- The weekly job now fetches workouts over `max(7, calendar_days)` once and reuses the 7-day slice for
  the training view. `COACH_WEEKLY_CALENDAR_DAYS=0` disables. Offline smoke **100/100**; venv-verified
  alignment over a 14-day window.

## v0.10.0 — 2026-06-03 — §22: implementation intentions (when/where cue on commitments)
- **Each commitment can carry an optional `when` cue** — a concrete when/where implementation intention
  ("after coffee, at the desk, single monitor"). Binding a task to a cue is one of the biggest
  follow-through levers, so the evening nudges for one on the non-negotiable especially.
- Captured in the evening `coach-data` block (`coach.py`), rendered in the log as an italic suffix
  (`store.py`: `- [ ] … — *after coffee, at the desk*`), carried in `active_plan` to the morning, and
  surfaced to the morning persona as a `[cue: …]` (`bot._render_morning_context`) with an instruction to
  build the **first physical action + alarm timing** around it (`prompts/morning.md`). The evening
  persona captures it (`prompts/evening.md` + block schema). Checkbox-flip still matches the cue line.
- Optional throughout — no cue, no suffix; degrades cleanly. Offline smoke **97/97** (capture / render
  / flip-with-cue). Also: tidied the pasted executive-function brainstorm in DESIGN.md into a clean idea-backlog appendix.

## v0.9.2 — 2026-06-03 — more (tasteful) emoji in the bot's voice
- **Personas** now use emoji more liberally, matched to content (✅ done, 🏋️ strength, 🚴 biking,
  😴 sleep, 📚 deep work, ⏰/🎧 ritual, 🚀 launch). Calibrated by register: **liberal** in the morning
  (activation), **moderate** in the evening (held back when naming avoidance), and **sparing** in the
  weekly — where they're explicitly barred from softening a hard number or reading as flattery
  (anti-sycophancy stays intact).
- **Static moments:** evening close `✓ logged` → `✅ Logged`; morning close `✓ launched` → `🚀 Launched`.
- **Opener pools** gain a light emoji touch on a subset of variants (🌙 / ☀️ / 💪 / 🚀), most lines
  left clean for variety; morning `{sleep}{plan}` placeholders preserved (all 30 still format).
- No logic change; offline smoke 96/96.

## v0.9.1 — 2026-06-03 — Oura staleness guard (freshness-based)
- **`health.py`:** only use Oura sleep when last night's record actually **ended within
  `OURA_FRESHNESS_HOURS` (18)**. `_normalise` reads the most-recent night's `bedtime_end`; if it ended
  longer ago than the threshold the ring hasn't synced last night yet, so it returns `None` and the
  morning **asks sleep manually** instead of silently showing the prior night's numbers. **Fails open**
  if `bedtime_end` is missing/unparseable (keeps good data on a field rename); `0` disables.
- Chosen **freshness-based over date-matching** — confirmed sound by a 05:50 synced morning that
  correctly returned last night's 4.1h; using the record's own end-timestamp sidesteps Oura's
  date-labelling convention entirely. Completes the deferred half of §18.
- Offline smoke **96/96** (fresh / stale / missing-field / disabled).

## v0.9.0 — 2026-06-03 — §21: quick-capture /note inbox
- **`/note <thing>`** captures a to-do/idea instantly ("📝 Noted"); **`/notes`** lists the open inbox
  with ages. Open notes live in `state/notes.json` (atomic writes, gitignored, monotonic `n<seq>` ids
  so a resolved id is never reused).
- **Triage at the next evening.** The check-in injects an "Open notes to triage" block; the contract
  raises each note while planning tomorrow — convert to a commitment, keep parked, or drop. The
  `coach-data` block gained `notes_resolved` (ids acted on); `_finalize_evening` prunes those via
  `store.resolve_notes`, and anything left untouched resurfaces next evening (gentle, persistent).
- Pure scaffolding for working-memory / object-permanence (the executive-function "out of sight, out of mind"
  problem); cheap (one JSON file + two commands + one block field). Notes stay operational — they
  never enter `logs/`; a note's record is the commitment it becomes.
- Offline smoke **92/92** (add/load/resolve round-trip, monotonic ids, `notes_resolved` parsing);
  venv-verified the triage render + resolve flow.

## v0.8.0 — 2026-06-03 — §20: keystone-cadence engine (generalises the strength nudge)
- **Generalised the §19 strength nudge** into a config-driven keystone engine (`cadence.py`,
  `config.KEYSTONES`). Ships with **strength** (gap 3, as before) and **deep work** (gap **2**,
  **weekends excluded**). The evening surfaces a combined "Cadence nudges" block listing every lapsed
  keystone, most-overdue first; the persona weaves the top one into tomorrow's non-negotiable.
- **The gap rule** counts days after the last-done date up to today, counting only weekdays for
  weekend-excluded keystones — and such keystones never nudge on a Sat/Sun evening. So a deep work session
  on Friday isn't "overdue" on Monday; the weekend doesn't count.
- **"Last done"** = the more recent of HealthFit (`last_type_date`, workout type substring) and the
  log (`last_done_match_date`, a checked `- [x]` commitment matching keywords). deep work is log-only, so it
  only nudges from a real gap (no false drought nags); HealthFit-backed keystones also nudge on a
  trusted objective absence.
- Refactor: `healthfit.last_strength_date`→`last_type_date(match)`, `store.last_done_strength_date`→
  `last_done_match_date(keywords)`; `bot.py` strength helpers replaced by `cadence` + a combined
  renderer. Per-keystone tunable/disable via `config.KEYSTONES` (and `COACH_*_NUDGE_DAYS`).
- Offline smoke **80/80** (gap rule, weekend suppression, ordering, drought); venv-verified the
  combined strength+deep work evening nudge. Training-day hype (§19) unchanged.

## v0.7.0 — 2026-06-03 — strength cadence nudge + training-day hype (evening)
- **Strength reminder.** If the most recent strength session was **≥3 days ago**
  (`STRENGTH_NUDGE_DAYS`), the evening check-in injects a nudge so the contract steers *tomorrow's*
  non-negotiable toward strength (the user's case: strength Sun → idle Mon/Tue/Wed → Wed evening nudges
  for Thu). "Last strength" takes the more recent of **HealthFit** (`last_strength_date`, type
  contains "strength") and the **log** (`store.last_done_strength_date`, a checked `- [x]` strength
  commitment — fallback when HealthFit's off). No record in-window → nudge only if HealthFit is on
  (trust an objective absence; stay quiet when we merely lack data).
- **Training-day hype.** If the day's HealthFit exercise totals **≥120 min** (`EXERCISE_HYPE_MINUTES`)
  OR **any** strength session happened, the evening gives earned, specific credit for it — explicitly
  framed as honest, data-grounded acknowledgement, **not** inflated praise (consistent with
  anti-sycophancy: the data verifies the effort).
- Both fold into the existing evening check-in (no new push/schedule); the day's workouts + strength
  status are fetched off-thread at evening open. `prompts/evening.md` notes both blocks. Either is
  tunable/disable-able via env (`0` off). Offline smoke **70/70**; venv-verified end to end.

## v0.6.2 — 2026-06-03 — expand opener pools to 30 each
- Grew `prompts/evening_openers.md` and `prompts/morning_openers.md` to **30 variants apiece** (more
  novelty per check-in — helpful for an executive-function-leaning brain that habituates to sameness). Verified all
  30 morning templates format with `{sleep}`/`{plan}`, evening variants are brace-free, no duplicates.

## v0.6.1 — 2026-06-03 — opener variation (editable pools)
- **Morning & evening openers now rotate.** New editable pools `prompts/evening_openers.md` and
  `prompts/morning_openers.md` — `---`-separated variants, leading `#` comment lines ignored; the bot
  picks one at random per check-in (`store.read_variants`, `bot._pick_evening_opener` /
  `_morning_opener`). Morning variants keep `{sleep}`/`{plan}` placeholders the bot fills. Absent or
  malformed file → the built-in line (graceful). The chosen evening opener is stored in state so the
  transcript reflects what was actually sent.
- **One canonical persona kept** per check-in — only the opening line varies, so the rationale-bearing
  prompt isn't fragmented (binding §1). All three personas *and* the opener pools are editable live
  (read fresh each turn — no restart needed).
- Offline smoke **64/64**; verified the real pools rotate and placeholders fill in the venv.

## v0.6.0 — 2026-06-03 — §18: HealthFit workouts (cycling + GymBook strength)
- **Workout integration** (`healthfit.py`, new): reads HealthFit's one-file-per-workout auto-export.
  The filename (`YYYY-MM-DD-HHMMSS-<Type>-<App>.{csv,fit}`) carries date/time/type/source, so it works
  for both formats with no binary FIT parser; CSVs (per-second track rows) additionally yield
  **duration** (first→last timestamp) and **avg HR**. HealthFit can emit both a `.csv` and `.fit` for
  one workout, so entries are **deduped** on (date,time,type,source) with the richer CSV winning.
- **Consumption.** Today's workouts inject into the **evening** check-in so the contract cross-checks
  the planned-vs-actual workout objectively (`bot.py` `_render_evening_workouts`; `prompts/evening.md`);
  the week's workouts feed the **weekly** review's training-consistency read (`prompts/weekly.md`).
  Fetched off the event loop (`asyncio.to_thread`) at evening open (manual + 23:00 ping) and in the
  weekly job.
- **Optional, like Oura** (`config.HEALTHFIT_DIR`, `.env.example`): no dir → `[]`, fully usable and
  shareable without it; any read error degrades to "no workouts", never crashes. Startup log shows
  HealthFit on/off.
- Verified against the user's **real export folder** (Indoor Cycling 38 min / Strength Training–GymBook
  63 min, both deduped & enriched). Offline smoke **60/60**; all modules import in the venv.
- Still deferred (the other half of §18): the **Oura staleness guard** — awaits a synced-morning
  date-labelling check.

## v0.5.2 — 2026-06-03 — routine tracking in the weekly review
- **Routines are now tracked, not just asked.** Both daily end-blocks gain an optional `routine_done`
  bool (`coach.py`): the morning and evening personas set it from what the user reports. It renders into
  the log as a parseable token — `morning routine: done|skipped` on the morning line, `evening
  routine: done|skipped` on the evening header (`store.render_*_entry`) — and `store.summarize_week`
  folds **morning/evening routine hit-rates** into the weekly anchor (e.g. `morning routine 5/7`).
  `prompts/weekly.md` reports them as keystone-habit signals (erosion there tends to precede the
  bigger slides).
- **Graceful + honest.** `routine_done` is `None`/absent when it never came up, so older or skipped
  entries are never miscounted. Adherence is **self-reported at check-in time** — for the evening
  (whose wind-down often happens after the 23:00 check-in) the flag records done-or-firmly-committed,
  not a post-hoc verification. Chosen over a second review cycle to keep it cheap (binding §1).
- Offline smoke **50/50**; all modules import in the venv. Live confirmation pending on the next
  morning/evening check-ins + a `/weekly`.

## v0.5.1 — 2026-06-02 — routine check-in + weekly sleep averages + longer weekly
- **Daily routine.** The morning and evening personas now ask whether the user has done his
  **morning / evening routine** (`prompts/morning.md`, `prompts/evening.md`). Morning keeps it light so
  it never stalls the launch; evening folds it into the honest accounting (done, or still to do).
- **Weekly sleep averages.** `store.summarize_week` now adds the week's **mean sleep duration** and
  **mean sleep score** to the computed anchor (parsed from morning entries; included only when the
  data exists), and `prompts/weekly.md` reports them to read the week's recovery.
- **Longer weekly.** the user reads Telegram mostly on desktop, so the weekly review is allowed to develop
  the analysis properly (still focused, not a wall of text); `MAX_TOKENS_WEEKLY` 2000 → 2500, and the
  persona's Voice note is updated accordingly. Daily check-ins stay brief (activation register).
- Offline smoke **42/42**; all modules import in the venv.

## v0.5.0 — 2026-06-02 — §17: weekly reviewer (the blunt one)
- **The blunt weekly reflection** (`prompts/weekly.md`, `bot.py`, `store.py`, `coach.py`,
  `config.py`): a Sunday-evening one-way review (Opus) over the trailing 7 logical days of the log,
  grounded in the §16 follow-through data. `store.read_recent_days(7)` (spans the month boundary) +
  `store.summarize_week` (a one-line computed anchor: commitments done/total, non-negotiable hit rate,
  mean energy, missed check-ins) feed `prompts/weekly.md`; posted chunked under Telegram's 4096 cap.
  Also on demand via **`/weekly`** (handy for tuning the persona). `coach.reply` gains an optional
  `max_tokens` (`MAX_TOKENS_WEEKLY=2000`).
- **Timing:** scheduled **Sunday 22:55** (`WEEKLY_REVIEW` / `WEEKLY_REVIEW_DAY=0`, PTB `run_daily`
  `days=(0,)` = Sunday) — the user's call: land it at the *start* of the evening check-in window, just
  before the 23:00 ping, so they read the week, then closes the day. (Plan had 21:00.)
- **Tone is the point** (binding §2/§4): honest, thorough, non-sugarcoating, but never the drill
  sergeant — bluntness as precision, not cruelty; mood/sleep read to *calibrate*, never as ammunition;
  ends in 1–2 small levers; nudges toward human accountability where stakes are real. The persona is
  editable markdown so the user owns the voice.
- **Housekeeping:** README refreshed to the current feature set (was stale at Slice 1); stale editor
  `*.tmp.*` artifacts purged from the working dir. Offline smoke **40/40**; all modules import in venv.
- Pending: a first live `/weekly` to calibrate tone against a real week.

## v0.4.0 — 2026-06-02 — §16: checkbox-flip (follow-through)
- From the second evening on, the contract **reviews yesterday's plan and flips `- [ ]` → `- [x]`**
  in that day's log entry for what got done — turning commitments into a measurable follow-through
  rate (the data the weekly reviewer will read). `yesterday_done` (bool list aligned to the reviewed
  commitments) drives `store.flip_commitments` (text-matched within the dated section, atomic,
  idempotent). `prompts/evening.md` gains the review step; `bot.py` injects the prior `active_plan`
  as review context and flips at finalize; `coach.py` normalises `yesterday_done`.
- Offline smoke 32/32; all modules import in the venv. Live two-day cycle pending to confirm e2e.
- Recorded for later: HealthFit imports **both cycling + GymBook**; add an Oura **staleness guard**
  (use sleep only when it's actually last night's) — §18 / §15 notes.

## v0.3.1 — 2026-06-02 — fix: Oura sleep duration
- **`health.py`:** Oura dates the detailed `sleep` record by the sleep *period* (begins the night
  before), so the old `day-1` window missed it and `slept_hours` never came through. Now queries
  `day-2 … day+1` and takes the most recent `long_sleep` + the latest daily score/readiness. Verified
  live against a real token: `slept_hours` / `hrv` / `resting_hr` / `sleep_score` / `readiness` all
  populate. Confirms the v2 field names from §15's open item.
- Reminder: open the Oura app in the morning so the ring uploads last night *before* `/morning`.

## v0.3.0 — 2026-06-02 — Slice 3: morning activation loop + optional Oura
- **Morning loop** (`/morning`, `prompts/morning.md`, `bot.py`): self-initiated; a templated opener
  that already knows last night's sleep + yesterday's non-negotiable; short triage; **terminates in
  the launch ritual** (first physical action + alarm/music), then stops. Logs energy + slept + first
  action via an invisible `coach-morning` block. 13:00 backstop (one nudge, no forced miss-log).
- **Optional Oura** (`health.py`, `oura_auth.py`): OAuth2 with single-use rotating refresh token
  (persisted to `state/oura_token.json`); fetches sleep duration + score + HRV + readiness off the
  event loop; absent creds or any error → the morning asks sleep manually. Fully usable without Oura.
- **Plumbing:** `active_plan` stashed in `current.json` at evening finalize (evening↔morning link;
  seeds the future checkbox-flip); generalised stale-state self-heal; `extract_block` generalised for
  `coach-data` / `coach-morning`. Offline smoke 28/28; venv import clean.
- Note: exact Oura v2 field names to be confirmed on first live run with a real token.

## v0.2.0 — 2026-06-01 — Slice 2: scheduled evening loop + launchd
- **JobQueue scheduling** (`bot.py`): 23:00 evening ping (opens the check-in, sends the static
  opener, exits), 02:00 backstop nudge, 02:45 miss-logger (records the miss as data + clears state).
  Times are tz-aware (your configured timezone, DST-safe); verified next ping = 23:00 tonight against live
  PTB 22.7 / APScheduler 3.11.2.
- **Self-heal:** the 23:00 ping reconciles an evening left open from an earlier day (process down
  when the miss job should have run) by logging it missed before opening the new one.
- **launchd** (`deploy/com.coach-bot.plist`, RunAtLoad + KeepAlive) + README deploy steps for the
  Mac; `*.log` gitignored. Cross-platform: on Windows, just run `python bot.py` and leave it up.

## v0.1.0 — 2026-06-01 — Slice 1 verified + external/scheduled commitments
- **Slice 1 verified end-to-end.** Live Telegram↔Claude `/evening` round-trip produced a correct
  dated log entry, raw transcript, and a clean state reset (local `+03:00` resolved correctly).
  The evening-contract MVP works on real conversation.
- **Captured external/scheduled commitments** (`prompts/evening.md`, `coach.py`, `store.py`): each
  commitment now has an `external` flag. External items (work shifts, classes, appointments) are
  tracked with a checkbox and render with a `**(scheduled)**` tag — the weekly-reviewer signal for a
  **workday** — but don't count toward the ≤3 discretionary limit and are never the non-negotiable.
  `_smoke_offline.py` extended to cover them (22 checks pass).

## v0.0.7 — 2026-06-01 — `requirements.txt`, `.gitignore`, `README.md` (+ `_smoke_offline.py`)
- **Added project scaffolding.** requirements (PTB[job-queue], anthropic, python-dotenv, tzdata);
  .gitignore (secrets + runtime data + caches + local smoke test); README (setup, chat-id bootstrap,
  usage, Mac deploy). Added gitignored `_smoke_offline.py` for offline syntax/logic checks.

## v0.0.6 — 2026-06-01 — `bot.py`
- **Added `bot.py`** — the single `run_polling()` process for Slice 1: `/start` (help + chat-id
  bootstrap), `/evening`, `/done`, and a text handler, all gated to the user's chat id. `_run_turn`
  drives the Claude call with graceful API-error rollback; `_finalize_evening` writes the log +
  transcript and resets state on a valid end-block. `main()` fails fast via `config.validate()`.

## v0.0.5 — 2026-06-01 — `prompts/evening.md`
- **Added `prompts/evening.md`** — the evening "contract" persona: warm-but-honest activation
  register, names avoidance without inflating praise, facilitates human accountability, keeps the
  plan ≤3 with one non-negotiable, and closes with the exact `coach-data` block.

## v0.0.4 — 2026-06-01 — `coach.py`
- **Added `coach.py`** (built with the `claude-api` skill) — async `reply()` via `AsyncAnthropic`
  (lazy import/construct), persona in a cached `system` block, full transcript resent each call.
  `extract_end_block()` + lenient `validate_evening_block()` parse/normalise the `coach-data` block
  without ever crashing the handler. Daily model `claude-sonnet-4-6` (the user's explicit choice).

## v0.0.3 — 2026-06-01 — `store.py`
- **Added `store.py`** — logical-day helper (`(ts − 5h).date()`), atomic state I/O, pure
  renderers (`render_evening_entry`, `render_transcript_entry`), and append-only writers
  (`append_evening`, `append_missed`). Pure vs. I/O split for offline testability.

## v0.0.2 — 2026-06-01 — `config.py`, `.env.example`
- **Added `config.py`** — settings/secrets loader. Import-safe (optional dotenv, lazy `tz()`,
  no raise on missing secrets); `validate()` fails fast at startup. Holds models, paths, the
  logical-day boundary hour, check-in clock times (for Slice 2+), and the static evening opener.
- **Added `.env.example`** — committed template; chat id blank for first-run bootstrap.

## v0.0.1 — 2026-06-01
- **Added `DESIGN.md`** — pre-development design & recovery document capturing the settled plan:
  purpose, the two binding principles, the user, cadence & personas, settled parameters,
  architecture, storage model, file layout, check-in mechanism, end-block data contract,
  dev/deploy workflow, build order, known silent-failure modes, and a decisions table with
  binding rationale. Serves as the handoff anchor if this conversation is lost.
- **Added `CHANGELOG.md`** — this file.
- **Status:** planning complete; awaiting "go" for Slice 1 (evening-contract MVP). No project code yet.
