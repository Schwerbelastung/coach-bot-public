# coach-bot

A personal AI **coach** delivered through a Telegram bot. The brain runs on a small always-on machine
(e.g. a Mac Mini) and reasons via the Claude API; Telegram is only a message relay. It's an "ambitious
conscience" — external structure for **task initiation** across deep work, training, sleep, and eating —
not a companion.

It's built around one person's habits but is designed to be made your own — see **Personalizing &
publishing** below.

**Design & rationale:** see [DESIGN.md](DESIGN.md) (the living spec + recovery doc) and
[CHANGELOG.md](CHANGELOG.md) (granular history). The rationale there is binding — several choices
are deliberately counterintuitive.

## Status
Full daily + weekly loop, all in one process:
- **Evening "contract"** — `/evening` (and a scheduled 23:00 ping) opens an honest accounting of today
  plus a small ranked plan for tomorrow; closes with a structured block that lands a dated entry in
  `logs/`. The *next* evening reviews that plan and flips `- [ ]` → `- [x]` for what got done
  (follow-through rate), and asks about the **evening routine**. It also cross-checks the day's
  **HealthFit workouts**, gives earned **hype** on a real training day (≥2h exercise or any strength),
  and runs **keystone-cadence nudges** (e.g. strength, deep work) that steer tomorrow's non-negotiable
  when a habit has lapsed. Pin a clock time to a commitment and you get a **5-min-before Telegram
  reminder** — delivered by a frequent sweep of a persisted file, so a misfire, restart, or brief sleep
  can't drop it. Missed-evening backstop (02:00 nudge / 02:45 miss-log).
- **Morning activation** — self-initiated `/morning`; a context-aware opener (last night's Oura sleep
  + yesterday's non-negotiable), short triage, asks the **morning routine**, and terminates in the
  launch ritual. 13:00 backstop.
- **Weekly reviewer** — the blunt one. A Sunday-evening one-way reflection (Opus) over the trailing
  week of the log, grounded in follow-through, routine adherence, sleep, and workouts. Surfaces **honest
  streaks** (real current/longest non-negotiable runs — earned credit, never flattery) and reads **last
  week's review** to track patterns across weeks (escalate a repeat, credit an improvement). Also via `/weekly`.
- **Quick-capture `/note`** — dump a to-do/idea anytime; the next evening resurfaces open notes to
  triage into commitments (`/notes` lists the inbox).
- **Oura sleep** (optional) — OAuth2; injected into the morning, with a **freshness guard** (if the
  ring hasn't synced last night yet, it asks manually rather than show a stale night). Absent → off.
- **HealthFit workouts** (optional) — reads the per-workout auto-export (cycling + GymBook strength);
  today's sessions inform the evening cross-check, the week's inform the weekly review. Absent → off.
- **Rough-patch safety nets** — a **reset mode** that drops pressure to one tiny win after a string of
  missed evenings/skipped non-negotiables, and a **multi-day sleep-debt signal** that shrinks the ask
  when short nights stack up (duration only — never "sleep earlier").
- **Snooze** — `/snooze [N]` silences the bot for sick/rest/travel days: no pings, and those days aren't
  logged as misses (so they don't trip reset mode or break a streak). `/snooze off` resumes.
- **External accountability** — `/accountability [who]` drafts a short, **honest** first-person status
  from the log (grounded in the real numbers, never inflated) for you to copy-paste and send to an
  advisor or friend. The bot is deliberately weak as a consequence, so this routes the stakes to a
  real human. An optional recipient (`/accountability advisor`) shapes the tone.
- **Variety** — morning/evening openers rotate from editable pools; all personas + pools are editable
  live (read fresh each turn, no restart).

See the roadmap and binding rationale in [DESIGN.md](DESIGN.md).

## Layout
- `bot.py` — the always-on `run_polling()` process (commands, message handler, scheduled jobs)
- `coach.py` — Claude calls + end-block parsing (no Telegram)
- `store.py` — markdown log, transcript archive, state file + `/note` inbox, the logical-day rule, weekly read
- `config.py` / `.env` — secrets and settings, incl. the `KEYSTONES` table (`.env` is gitignored)
- `cadence.py` — keystone-cadence engine (which habits have lapsed; the gap/weekend rule)
- `health.py` / `oura_auth.py` — optional Oura sleep (OAuth2; `oura_auth.py` is the one-time setup)
- `healthfit.py` — optional HealthFit workout reader (filename-driven; cycling + GymBook strength)
- `prompts/*.md` — the three personas (`evening`/`morning`/`weekly`) + the `*_openers.md` rotation pools
- `logs/` · `transcripts/` · `state/` — runtime data (gitignored; created on first run)

## Setup
Requires Python 3 (3.12–3.13 recommended; 3.14 works if all dependency wheels are available).

```sh
python -m venv venv
# activate —  Windows: venv\Scripts\activate   |   macOS: source venv/bin/activate
pip install -r requirements.txt
```

Then copy `.env.example` → `.env` and fill in `TELEGRAM_TOKEN` and `ANTHROPIC_API_KEY`.

> **macOS / Anaconda users:** build the venv with a *standalone* Python, **not** the `(base)` conda
> interpreter. An old Anaconda can be `SIGKILL`ed mid-`venv` on current macOS (its subprocesses crash),
> which shows up as cryptic `ensurepip` / "no writable envs dir" errors. Do:
> `conda deactivate` → `brew install python@3.13` → `/opt/homebrew/bin/python3.13 -m venv venv`.

## First run (also captures your chat id)
```sh
python bot.py
```
Leave `TELEGRAM_CHAT_ID` blank the first time, message the bot anything, and it replies with your
chat id. Paste that into `.env`, restart, and the bot will only ever talk to you.

## Use
In Telegram:
- **/evening** — close out the day; the coach wraps up with a short sign-off and a dated entry lands
  in `logs/YYYY-MM.md` (raw turns in `transcripts/YYYY-MM.md`).
- **/morning** — set today's first move (uses Oura sleep if configured).
- **/note** `<thing>` — capture a to-do/idea anytime; the next evening resurfaces open notes to triage
  into commitments (`/notes` lists the inbox).
- **/weekly** — generate the blunt weekly review on demand (also fires automatically Sunday evening).
- **/accountability** `[who]` — draft an honest status message from the log to copy-paste and send to a
  real person (advisor/friend); the optional `[who]` shapes the tone. Routes the stakes to a human.
- **/snooze** `[N]` — go quiet for N rest/sick days (default today); those days don't count as misses.
  **/snooze off** resumes. Manual /evening and /morning still work while snoozed.
- **/done** — force a clean close if the model ends sloppily.

Once `TELEGRAM_CHAT_ID` is set, the evening ping (23:00), backstops, and the Sunday weekly review run
on their own — just keep the process up. Times and the weekly day are overridable in `.env`
(see `.env.example`). The persona voices live in `prompts/*.md` and are safe to edit directly.

## Running the bot
The bot is a single long-running `python bot.py` process — every scheduled job (the evening ping,
backstops, the Sunday review, timed reminders) lives *inside* it. So the rule is simply: **keep the
process up and keep the host awake.**

> **Run exactly one instance at a time.** Telegram allows only one long-poller per bot token, and the
> Oura refresh token rotates on every use — two machines running at once will conflict on both. When you
> move from the Windows dev box to the Mac, **stop the Windows process first.**

### Windows (development box)
From the repo folder, in PowerShell:
```powershell
venv\Scripts\activate
python bot.py
```
Leave the window open (minimised is fine). Stop with **Ctrl-C**. While Windows is the host, set
**Settings → System → Power & sleep → Sleep = Never**, or the scheduled pings won't fire when it sleeps.

### macOS (Mac Mini — the always-on home)
Develop on Windows, run here. Clone with **git** (not via Dropbox) so runtime data stays local: clone
into `/Users/<you>/coach-bot`, create the venv + `.env` there (see the macOS note under **Setup**), and
`git pull` to update — `.env`, `logs/`, `transcripts/`, `state/`, and `venv/` are gitignored, so pulls
never clobber data. (To carry history over once, copy `logs/`, `transcripts/`, and `state/` from the old
host into the clone.)

**First, a foreground test run** (proves `.env` + venv + Oura before handing off to launchd):
```sh
caffeinate -s python bot.py     # -s keeps the Mac awake while it runs; Ctrl-C to stop
```
Message the bot `/start` in Telegram and confirm it replies.

**Then supervise it with launchd** (auto-start at login, restart on crash):
```sh
# point the plist at your paths (sets USERNAME to your short name)
sed -i '' "s/USERNAME/$(whoami)/g" deploy/com.coach-bot.plist
cp deploy/com.coach-bot.plist ~/Library/LaunchAgents/

# load it — modern macOS (incl. macOS 26):
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.coach-bot.plist
launchctl print gui/$(id -u)/com.coach-bot     # look for: state = running
# (older macOS instead: launchctl load ~/Library/LaunchAgents/com.coach-bot.plist)
```
**Disable sleep so the 23:00 ping can fire** — launchd restarts a *crash*, not a *sleeping* Mac
(DESIGN.md §13):
```sh
sudo pmset -c sleep 0
```
Logs land in `coach-bot.out.log` / `coach-bot.err.log` in the repo root — watch with
`tail -f coach-bot.err.log`.

**Update / restart later:**
```sh
git pull
launchctl kickstart -k gui/$(id -u)/com.coach-bot    # restart to load the new code
```
**Stop the service entirely:** `launchctl bootout gui/$(id -u)/com.coach-bot`.

## Personalizing & publishing
The tracked files ship **generic templates** so the repo can be public. Your own voice and habits live
in your `.env` and a gitignored folder — nothing personal needs to be committed.

**Make it your own** (all optional; sensible defaults work out of the box):
- **Personas** — the coach's voice lives in `prompts/*.md` (evening / morning / weekly / accountability)
  and the `*_openers.md` rotation pools. Either edit them in place, or keep a *private* set: copy them to
  a gitignored folder and point the bot at it with `COACH_PROMPT_DIR` (e.g. `COACH_PROMPT_DIR=personal-backup/prompts`).
  They're read fresh every turn — no restart needed.
- **Timezone** — set `COACH_TIMEZONE` to your IANA zone (e.g. `Europe/London`); default is `UTC`.
- **Keystone habits** — the cadence nudges default to generic `strength` + `deep work`. Tailor them by
  editing `config.KEYSTONES`, or set `COACH_KEYSTONES` in `.env` to a JSON array of the same shape (it
  overrides the list, keeping your personal habits out of a public repo).
- **Schedule, models, leads, etc.** — every knob is an optional `.env` override; see `.env.example`.

**Keeping personal data private.** These are gitignored and never published: `.env` (secrets),
`logs/` · `transcripts/` · `state/` (your actual data), and `personal-backup/` — a full local mirror of
your personal version of every file (kept in sync via your own backup, e.g. Dropbox). Point
`COACH_PROMPT_DIR` at `personal-backup/prompts` and your live bot runs *your* personas while the repo
ships generic ones.

**Publishing the repo.** Genericizing the current files does **not** scrub your personal data from past
git history. For a clean public release, publish a **fresh repo with no history** rather than flipping
this one public. Build it from a `git clone`, which copies only the tracked (generic) files — never
`personal-backup/`, `.env`, `logs/`, etc.:
```sh
git clone /path/to/this/repo coach-bot-public   # tracked files only — no personal data
cd coach-bot-public
rm -rf .git && git init && git add -A && git commit -m "Initial public release"
# then publish coach-bot-public to a new, empty GitHub repo (GitHub Desktop: Add → Publish)
```
Keep this repo private as your working copy (with full history + `personal-backup/`).

## Offline check
`python _smoke_offline.py` runs a no-network, no-secrets sanity check of the storage + parsing logic
(this file is a local dev aid and is gitignored — copy it from your working tree if you want it).

## License
MIT — see [LICENSE](LICENSE).
