"""coach-bot configuration.

Loads secrets and settings from a local ``.env`` (never committed). Importing
this module is intentionally side-effect-light: it does NOT raise if secrets are
missing and does NOT construct the timezone, so the pure logic in ``store.py`` /
``coach.py`` stays importable for offline tests. Call :func:`validate` at process
startup (``bot.py``) to fail fast on missing essentials.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

# python-dotenv is optional at import time (offline smoke tests run without it).
try:
    from dotenv import load_dotenv
except ImportError:  # pragma: no cover
    def load_dotenv(*_args, **_kwargs):  # type: ignore
        return False

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


def _get(name: str, default: str | None = None) -> str | None:
    val = os.getenv(name)
    return val if (val is not None and val.strip() != "") else default


# --- Secrets ---------------------------------------------------------------
TELEGRAM_TOKEN = _get("TELEGRAM_TOKEN")
ANTHROPIC_API_KEY = _get("ANTHROPIC_API_KEY")

_raw_chat_id = _get("TELEGRAM_CHAT_ID")
CHAT_ID: int | None = int(_raw_chat_id) if _raw_chat_id else None

# --- Models ----------------------------------------------------------------
MODEL_DAILY = _get("COACH_MODEL_DAILY", "claude-sonnet-4-6")
MODEL_WEEKLY = _get("COACH_MODEL_WEEKLY", "claude-opus-4-8")
MAX_TOKENS = int(_get("COACH_MAX_TOKENS", "1024"))
# The weekly review is one-shot Opus reasoning over a week of log, read on desktop — give it room
# to develop the analysis (not a phone-length blurb), while still landing well under Telegram's cap.
MAX_TOKENS_WEEKLY = int(_get("COACH_MAX_TOKENS_WEEKLY", "2500"))

# --- Time / scheduling -----------------------------------------------------
TIMEZONE_NAME = _get("COACH_TIMEZONE", "UTC")  # set COACH_TIMEZONE in .env to your IANA zone

# The "logical day" rolls over at this local hour: anything earlier belongs to
# the previous date. 5 AM sits after a typical late bedtime, so an
# after-midnight evening check-in files under the day it was accounting for.
LOGICAL_DAY_BOUNDARY_HOUR = int(_get("COACH_DAY_BOUNDARY_HOUR", "5"))

# Check-in clock times (HH:MM, local). Used from Slice 2 (JobQueue) onward.
EVENING_PING = _get("COACH_EVENING_PING", "23:00")
EVENING_BACKSTOP = _get("COACH_EVENING_BACKSTOP", "02:00")
EVENING_MISS = _get("COACH_EVENING_MISS", "02:45")
MORNING_BACKSTOP = _get("COACH_MORNING_BACKSTOP", "13:00")

# Weekly reviewer (the blunt one). Sunday evening, deliberately a few minutes BEFORE the
# evening ping so the week's reflection lands at the START of the evening check-in window —
# the user reads the review, then closes the day. Day index follows PTB run_daily: 0 = Sunday.
WEEKLY_REVIEW = _get("COACH_WEEKLY_REVIEW", "22:55")
WEEKLY_REVIEW_DAY = int(_get("COACH_WEEKLY_REVIEW_DAY", "0"))
# A small ASCII consistency calendar is appended to the weekly review covering this many trailing
# days (non-negotiable follow-through + strength/cycling when HealthFit is on). 0 disables it.
WEEKLY_CALENDAR_DAYS = int(_get("COACH_WEEKLY_CALENDAR_DAYS", "14"))

# Training-day hype: if the day's HealthFit exercise totals >= this many minutes (or any
# strength session happened), the evening coach gives earned, data-grounded credit. 0 disables.
EXERCISE_HYPE_MINUTES = int(_get("COACH_EXERCISE_HYPE_MINUTES", "120"))

# --- Circuit-breaker / reset mode (§24) ------------------------------------
# When a bad streak shows up in the trailing window, the NEXT check-in softens (drops the
# accounting/pressure, offers a clean reset + one tiny win) — protective against a shame spiral.
# Triggers if EITHER signal crosses its threshold; set a threshold to 0 to disable that signal.
RESET_WINDOW_DAYS = int(_get("COACH_RESET_WINDOW_DAYS", "7"))
RESET_MISS_THRESHOLD = int(_get("COACH_RESET_MISS_THRESHOLD", "3"))   # missed evenings in the window
RESET_SKIP_THRESHOLD = int(_get("COACH_RESET_SKIP_THRESHOLD", "3"))   # non-negotiables missed in a row

# --- Multi-day sleep-debt signal (§25) -------------------------------------
# A night with <= SLEEP_DEBT_HOURS of *actual* sleep counts as "short". When SLEEP_DEBT_MIN_RUN
# short nights occur back to back, the morning shrinks the ask and the weekly can explain a slump.
# Tracks DURATION only, never bedtime/earliness (respects a deliberately late sleep schedule). 0 disables.
SLEEP_DEBT_HOURS = float(_get("COACH_SLEEP_DEBT_HOURS", "6.5"))
SLEEP_DEBT_MIN_RUN = int(_get("COACH_SLEEP_DEBT_MIN_RUN", "2"))

# --- Timed-slot reminders (§26, §27) ---------------------------------------
# If the evening pins a specific clock time (`at`, 24h HH:MM) to a commitment, the bot pings this
# many minutes before that slot tomorrow. 0 disables the feature.
REMINDER_LEAD_MINUTES = int(_get("COACH_REMINDER_LEAD_MINUTES", "5"))
# Reminders are delivered by a periodic SWEEP of the persisted file (§27) rather than a fragile
# far-future one-shot timer (which APScheduler silently drops on a >1s misfire). The sweep fires any
# reminder that has come due and is still before its slot, so it survives misfires, restarts, and
# brief sleeps. This is the sweep interval in seconds — small enough that the ping lands close to the
# intended lead, large enough to be cheap. Must be < lead*60 so the window is never skipped over.
REMINDER_SWEEP_SECONDS = int(_get("COACH_REMINDER_SWEEP_SECONDS", "30"))

# --- Honest streaks (§28) --------------------------------------------------
# The weekly review surfaces real, data-grounded non-negotiable streaks (current + longest) over this
# trailing window. Earned credit, never inflated — a 1-day "streak" is not a streak. 0 disables.
STREAK_LOOKBACK_DAYS = int(_get("COACH_STREAK_LOOKBACK_DAYS", "30"))

# --- Snooze / rest days (§30) ----------------------------------------------
# `/snooze [N]` silences the bot for N days (sick, travel, deliberate rest): no pings, no backstops,
# no weekly, and crucially those days are NOT logged as misses, so they don't feed reset mode or break
# streaks. Manual /evening and /morning still work. `/snooze off` resumes early.
SNOOZE_MAX_DAYS = int(_get("COACH_SNOOZE_MAX_DAYS", "14"))  # guard against a typo'd /snooze 300

# --- External accountability (Section 31) ----------------------------------
# `/accountability [who]` drafts a short, honest, first-person status message from the log for the user
# to copy-paste and send to a real person (manager, mentor, friend) -- leaning into the binding principle
# that the bot is weak as a consequence, so route to HUMAN accountability. Reads this many trailing days;
# uses the weekly (Opus) model since calibrating an honest, non-inflated external status is the same job
# as the blunt weekly. Kept short (it's a message, not a report).
ACCOUNTABILITY_DAYS = int(_get("COACH_ACCOUNTABILITY_DAYS", "7"))
MAX_TOKENS_ACCOUNTABILITY = int(_get("COACH_MAX_TOKENS_ACCOUNTABILITY", "700"))

# --- Keystone-cadence engine (§20) -----------------------------------------
# Each keystone habit nudges the evening when it's lapsed. The "last done" date is the more
# recent of HealthFit (workout type contains `healthfit_match`) and the log (a checked `- [x]`
# commitment whose text contains any `log_keywords`). `max_gap_days` <= 0 disables a keystone;
# `exclude_weekends` makes weekend days not count toward the gap AND suppresses weekend nudges.
# The defaults below are generic EXAMPLES — tailor them to your own keystone habits, either by editing
# this list or by setting COACH_KEYSTONES in `.env` to a JSON array of the same shape (it overrides the
# list entirely, so your personal habits stay out of a public repo).
STRENGTH_NUDGE_DAYS = int(_get("COACH_STRENGTH_NUDGE_DAYS", "3"))
DEEPWORK_NUDGE_DAYS = int(_get("COACH_DEEPWORK_NUDGE_DAYS", "2"))
_DEFAULT_KEYSTONES = [
    {"name": "strength", "max_gap_days": STRENGTH_NUDGE_DAYS, "exclude_weekends": False,
     "healthfit_match": "strength",
     "log_keywords": ["strength", "lifting", "weights", "gym", "workout"]},
    {"name": "deep work", "max_gap_days": DEEPWORK_NUDGE_DAYS, "exclude_weekends": True,
     "healthfit_match": None,
     "log_keywords": ["deep work", "writing", "project", "study", "focus"]},
]
try:
    KEYSTONES = json.loads(_get("COACH_KEYSTONES") or "") or _DEFAULT_KEYSTONES
except (json.JSONDecodeError, TypeError):
    KEYSTONES = _DEFAULT_KEYSTONES

# --- Paths -----------------------------------------------------------------
# Persona/​opener prompts. Defaults to the tracked ``prompts/`` (generic templates in a public repo).
# Set COACH_PROMPT_DIR to read your own private personas instead (e.g. ``personal-backup/prompts``,
# which is gitignored) — a relative value is resolved against the repo root. This is how you keep your
# personalised voice out of a published repo while still running it. See README "Personalizing".
_prompt_dir = _get("COACH_PROMPT_DIR")
PROMPT_DIR = (
    Path(_prompt_dir) if (_prompt_dir and Path(_prompt_dir).is_absolute())
    else (BASE_DIR / _prompt_dir) if _prompt_dir
    else BASE_DIR / "prompts"
)
LOG_DIR = BASE_DIR / "logs"
TRANSCRIPT_DIR = BASE_DIR / "transcripts"
STATE_DIR = BASE_DIR / "state"
STATE_FILE = STATE_DIR / "current.json"
NOTES_FILE = STATE_DIR / "notes.json"  # quick-capture /note inbox (operational, gitignored)
REMINDERS_FILE = STATE_DIR / "reminders.json"  # pending timed-slot reminders (operational, gitignored)
SNOOZE_FILE = STATE_DIR / "snooze.json"  # active snooze window + rest-day history (operational, gitignored)
WEEKLY_ARCHIVE_FILE = STATE_DIR / "weekly_archive.md"  # past weekly reviews, for week-over-week memory

# --- HealthFit (optional workout integration; absent dir → feature simply disabled) ---
# Folder HealthFit auto-exports one file per workout into (filename encodes date/type/source).
# On the Mac, point this at the iCloud/Dropbox synced export folder. Blank → disabled.
HEALTHFIT_DIR = _get("HEALTHFIT_DIR")

# --- Oura (optional health integration; absent creds → feature simply disabled) ---
OURA_CLIENT_ID = _get("OURA_CLIENT_ID")
OURA_CLIENT_SECRET = _get("OURA_CLIENT_SECRET")
# Initial seed only; Oura refresh tokens are single-use and rotate, so the live
# one is persisted to OURA_TOKEN_FILE and used from there after the first refresh.
OURA_REFRESH_TOKEN = _get("OURA_REFRESH_TOKEN")
OURA_TOKEN_FILE = STATE_DIR / "oura_token.json"
# Staleness guard: only use Oura sleep if last night's record actually ended within this many
# hours (else the ring hasn't synced yet → ask manually instead of showing the prior night). 0 off.
OURA_FRESHNESS_HOURS = int(_get("COACH_OURA_FRESHNESS_HOURS", "18"))

# --- Personas / openers ----------------------------------------------------
# Static opener sent when an evening check-in starts (no API call on the send).
EVENING_OPENER = (
    "Evening. Let's close the day out honestly — what did today actually look "
    "like? The wins, the misses, and the stuff you dodged. All of it."
)

_TZ = None


def tz():
    """The configured timezone, constructed lazily (needs ``tzdata`` on Windows)."""
    global _TZ
    if _TZ is None:
        from zoneinfo import ZoneInfo

        _TZ = ZoneInfo(TIMEZONE_NAME)
    return _TZ


def validate() -> None:
    """Fail fast on missing essentials. Called at process startup."""
    missing = [
        name
        for name, val in (
            ("TELEGRAM_TOKEN", TELEGRAM_TOKEN),
            ("ANTHROPIC_API_KEY", ANTHROPIC_API_KEY),
        )
        if not val
    ]
    if missing:
        raise SystemExit(
            "Missing required env var(s): "
            + ", ".join(missing)
            + f".\nCopy .env.example to .env (in {BASE_DIR}) and fill them in."
        )
