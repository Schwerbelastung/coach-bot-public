"""Storage: the markdown log (source of truth), the transcript archive, and the
operational state file.

Pure render functions are deliberately separated from file I/O so they can be
unit-tested without touching disk. Stdlib-only (+ ``config``), so this module
imports cleanly without third-party deps — handy for offline smoke tests.
"""
from __future__ import annotations

import json
import os
import re
import tempfile
from datetime import date, datetime, time as dtime, timedelta
from pathlib import Path

import config

_DAY_HEADER_RE = re.compile(r"^## (\d{4}-\d{2}-\d{2}) \(", re.MULTILINE)


# --- Time / logical day ----------------------------------------------------
def now() -> datetime:
    """Current time, timezone-aware, in the configured zone."""
    return datetime.now(config.tz())


def logical_day(dt: datetime) -> date:
    """The logical day a timestamp belongs to. Anything before the boundary
    hour (05:00) counts as the previous date, so an after-midnight evening
    files under the day it was accounting for."""
    return (dt - timedelta(hours=config.LOGICAL_DAY_BOUNDARY_HOUR)).date()


# --- Operational state -----------------------------------------------------
def _default_state() -> dict:
    return {
        "mode": None,          # None | "evening" | "morning"
        "logical_day": None,   # ISO date string, stamped at check-in open
        "opened_at": None,     # ISO datetime string, stamped at check-in open
        "turns": [],           # [{"role": "user"|"assistant", "content": str}]
        "last_completed": {},  # {"evening": iso, "morning": iso}
        "active_plan": None,   # {"set_on": date, "commitments": [...]} — last evening's plan
        "context": None,       # morning-only: {"sleep": {...}|None, "plan": {...}|None}
        "opener": None,        # morning-only: templated opener text (for transcript fidelity)
    }


def load_state() -> dict:
    try:
        with open(config.STATE_FILE, encoding="utf-8") as f:
            data = json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return _default_state()
    return {**_default_state(), **data}


def save_state(state: dict) -> None:
    """Atomic write (temp file + os.replace) so a crash can't corrupt state."""
    config.STATE_DIR.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=config.STATE_DIR, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(state, f, indent=2, ensure_ascii=False)
        os.replace(tmp, config.STATE_FILE)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def reset_state(state: dict, mode_completed: str | None = None,
                completed_at: datetime | None = None,
                active_plan: dict | None = None) -> dict:
    """Return a fresh, cleared state, optionally recording a completion + new plan.

    ``active_plan`` carries across resets (the morning executes the evening's plan,
    and the next evening flips its checkboxes) unless a new one is supplied."""
    last = dict(state.get("last_completed", {}))
    if mode_completed and completed_at is not None:
        last[mode_completed] = completed_at.isoformat()
    fresh = _default_state()
    fresh["last_completed"] = last
    fresh["active_plan"] = active_plan if active_plan is not None else state.get("active_plan")
    return fresh


# --- Quick-capture /note inbox (§21) ---------------------------------------
def _load_notes_doc() -> dict:
    try:
        with open(config.NOTES_FILE, encoding="utf-8") as f:
            data = json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return {"notes": [], "seq": 0}
    data.setdefault("notes", [])
    data.setdefault("seq", 0)
    return data


def _save_notes_doc(data: dict) -> None:
    _atomic_write(config.NOTES_FILE, json.dumps(data, indent=2, ensure_ascii=False))


def load_notes() -> list[dict]:
    """Open notes, oldest first: ``[{id, text, created, day}, …]``."""
    return _load_notes_doc()["notes"]


def add_note(text: str, when: datetime | None = None) -> dict | None:
    """Append a captured note; returns it (or ``None`` for empty text). ``id`` is a persistent
    monotonic ``n<seq>`` so it never collides with a resolved note's id."""
    text = (text or "").strip()
    if not text:
        return None
    when = when or now()
    data = _load_notes_doc()
    data["seq"] = int(data.get("seq", 0)) + 1
    note = {"id": f"n{data['seq']}", "text": text,
            "created": when.isoformat(), "day": logical_day(when).isoformat()}
    data["notes"].append(note)
    _save_notes_doc(data)
    return note


def resolve_notes(ids) -> int:
    """Remove notes whose id is in ``ids`` (acted on at evening triage). Returns how many went.
    Unknown ids are ignored — a stray id from the model never errors."""
    ids = {str(i) for i in (ids or [])}
    if not ids:
        return 0
    data = _load_notes_doc()
    kept = [n for n in data["notes"] if n.get("id") not in ids]
    removed = len(data["notes"]) - len(kept)
    if removed:
        data["notes"] = kept
        _save_notes_doc(data)
    return removed


# --- Timed-slot reminders (§26) --------------------------------------------
def _load_reminders_doc() -> dict:
    try:
        with open(config.REMINDERS_FILE, encoding="utf-8") as f:
            data = json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return {"reminders": [], "seq": 0}
    data.setdefault("reminders", [])
    data.setdefault("seq", 0)
    return data


def _save_reminders_doc(data: dict) -> None:
    _atomic_write(config.REMINDERS_FILE, json.dumps(data, indent=2, ensure_ascii=False))


def load_reminders() -> list[dict]:
    """Pending reminders: ``[{id, fire_at, text}, …]``."""
    return _load_reminders_doc()["reminders"]


def save_reminders(items: list[dict]) -> None:
    """Replace the pending set (keeps the monotonic ``seq`` so ids never recycle)."""
    doc = _load_reminders_doc()
    doc["reminders"] = items
    _save_reminders_doc(doc)


def add_reminder(fire_at: str, text: str) -> dict:
    doc = _load_reminders_doc()
    doc["seq"] = int(doc.get("seq", 0)) + 1
    r = {"id": f"r{doc['seq']}", "fire_at": fire_at, "text": text}
    doc["reminders"].append(r)
    _save_reminders_doc(doc)
    return r


def remove_reminder(rid: str) -> None:
    doc = _load_reminders_doc()
    kept = [r for r in doc["reminders"] if r.get("id") != rid]
    if len(kept) != len(doc["reminders"]):
        doc["reminders"] = kept
        _save_reminders_doc(doc)


def commitment_fire_at(set_on_iso: str, at_hhmm: str, lead_minutes: int) -> datetime | None:
    """The reminder time for a commitment set on ``set_on_iso`` (its logical day) with clock time
    ``at_hhmm``: tomorrow's slot minus ``lead_minutes``, tz-aware. ``None`` on a bad time."""
    try:
        h, m = (int(x) for x in at_hhmm.split(":"))
        plan_date = date.fromisoformat(set_on_iso) + timedelta(days=1)
        slot = datetime.combine(plan_date, dtime(h, m), tzinfo=config.tz())
    except (ValueError, AttributeError):
        return None
    return slot - timedelta(minutes=lead_minutes)


def due_reminders(now_dt: datetime, lead_minutes: int) -> dict:
    """Partition the pending reminders for a sweep at ``now_dt`` (§27). Returns
    ``{"fire": [...], "drop": [...]}``:

    - **fire** — due now and still useful: ``fire_at <= now < fire_at + lead``. The upper bound is the
      slot itself, so a late sweep still lands *before* the slot, never after (a 5-min-before ping that
      arrives after the slot is just noise).
    - **drop** — stale (``now >= slot``) or unparseable: discard without firing.
    - reminders still in the future (``now < fire_at``) are left pending (neither list).

    This replaces the old far-future one-shot timer, which APScheduler silently dropped whenever the
    event loop wasn't free within its 1-second misfire window."""
    grace = timedelta(minutes=max(lead_minutes, 0))
    fire, drop = [], []
    for r in load_reminders():
        try:
            fa = datetime.fromisoformat(r["fire_at"])
        except (KeyError, ValueError, TypeError):
            drop.append(r)
            continue
        if now_dt < fa:
            continue
        if now_dt < fa + grace:
            fire.append(r)
        else:
            drop.append(r)
    return {"fire": fire, "drop": drop}


# --- Snooze / rest days (§30) ----------------------------------------------
def _load_snooze_doc() -> dict:
    try:
        with open(config.SNOOZE_FILE, encoding="utf-8") as f:
            data = json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return {"until": None, "days": []}
    data.setdefault("until", None)
    data.setdefault("days", [])
    return data


def snooze_until() -> date | None:
    """The last logical day currently snoozed (inclusive), or ``None`` if not snoozed."""
    raw = _load_snooze_doc().get("until")
    try:
        return date.fromisoformat(raw) if raw else None
    except (ValueError, TypeError):
        return None


def is_snoozed(day: date | None = None) -> bool:
    """True if ``day`` (default: the current logical day) falls within the active snooze window."""
    until = snooze_until()
    if until is None:
        return False
    return (day or logical_day(now())) <= until


def was_snoozed(day: date) -> bool:
    """True if ``day`` was recorded as a snoozed rest day (history — for the weekly's retrospective)."""
    return day.isoformat() in set(_load_snooze_doc().get("days", []))


def snoozed_days_in(days: list[date]) -> int:
    """How many of ``days`` were snoozed rest days (per the recorded history)."""
    hist = set(_load_snooze_doc().get("days", []))
    return sum(1 for d in days if d.isoformat() in hist)


def set_snooze(until: date, start: date | None = None) -> None:
    """Snooze through ``until`` (inclusive) starting at ``start`` (default today); record each covered
    day in the rest-day history so the weekly can later acknowledge it."""
    start = start or logical_day(now())
    doc = _load_snooze_doc()
    doc["until"] = until.isoformat()
    hist = set(doc.get("days", []))
    d = start
    while d <= until:
        hist.add(d.isoformat())
        d += timedelta(days=1)
    doc["days"] = sorted(hist)
    _atomic_write(config.SNOOZE_FILE, json.dumps(doc, indent=2, ensure_ascii=False))


def clear_snooze() -> None:
    """End the active snooze early (keeps the rest-day history intact)."""
    doc = _load_snooze_doc()
    doc["until"] = None
    _atomic_write(config.SNOOZE_FILE, json.dumps(doc, indent=2, ensure_ascii=False))


# --- Rendering (pure) ------------------------------------------------------
def _day_header(d: date) -> str:
    return f"## {d.isoformat()} ({d.strftime('%a')})"


def render_evening_entry(opened_at: datetime, block: dict) -> str:
    """Render a validated evening end-block into a log entry (no day header)."""
    energy = block.get("energy")
    energy_str = f"{energy}/10" if isinstance(energy, int) else "n/a"
    header = f"**Evening** — {opened_at.strftime('%H:%M')} · Energy {energy_str}"
    rd = block.get("routine_done")
    if rd is not None:
        header += " · evening routine: done" if rd else " · evening routine: skipped"
    lines = [header]
    today = (block.get("today") or "").strip()
    if today:
        lines.append(f"Today: {today}")
    lines.append("Commitments for tomorrow:")
    for c in block["commitments"]:
        if c.get("external"):
            tag = "**(scheduled)** "
        elif c.get("non_negotiable"):
            tag = "**(non-negotiable)** "
        else:
            tag = ""
        bits = []
        if (c.get("at") or "").strip():
            bits.append(f"⏰ {c['at'].strip()}")
        if (c.get("when") or "").strip():
            bits.append(c["when"].strip())
        suffix = f" — *{', '.join(bits)}*" if bits else ""  # clock time + when/where cue
        lines.append(f"- [ ] {tag}{c['text'].strip()}{suffix}")
    return "\n".join(lines)


def render_transcript_entry(logical_day_str: str, opened_at: datetime,
                            mode: str, display_turns: list[dict]) -> str:
    head = (f"## {logical_day_str} ({opened_at.strftime('%a')}) — "
            f"{mode.capitalize()} check-in (opened {opened_at.strftime('%H:%M')})")
    rows = [head]
    for t in display_turns:
        who = "coach" if t.get("role") == "assistant" else "you"
        rows.append(f"**{who}:** {str(t.get('content', '')).strip()}")
    return "\n\n".join(rows)


# --- Appending to month files ---------------------------------------------
def _month_file(dir_: Path, d: date) -> Path:
    return dir_ / f"{d.year:04d}-{d.month:02d}.md"


def _append_under_day(path: Path, d: date, entry: str) -> None:
    """Append ``entry`` under the ``## <day>`` header, creating the file/header
    as needed. Appends are monotonic in logical day, so the target day is always
    the last section (or new) — a plain append at EOF is always correct."""
    path.parent.mkdir(parents=True, exist_ok=True)
    header = _day_header(d)
    existing = path.read_text(encoding="utf-8") if path.exists() else ""
    chunk = ""
    if existing and not existing.endswith("\n"):
        chunk += "\n"
    if header not in existing:
        if existing:
            chunk += "\n"
        chunk += header + "\n\n"
    else:
        chunk += "\n"
    chunk += entry.rstrip() + "\n"
    with open(path, "a", encoding="utf-8") as f:
        f.write(chunk)


def _append_transcript(logical_day_str: str, opened_at: datetime, mode: str,
                       display_turns: list[dict]) -> None:
    d = date.fromisoformat(logical_day_str)
    path = _month_file(config.TRANSCRIPT_DIR, d)
    path.parent.mkdir(parents=True, exist_ok=True)
    entry = render_transcript_entry(logical_day_str, opened_at, mode, display_turns)
    sep = "\n\n" if path.exists() and path.stat().st_size > 0 else ""
    with open(path, "a", encoding="utf-8") as f:
        f.write(sep + entry.rstrip() + "\n")


def append_evening(logical_day_str: str, opened_at: datetime, block: dict,
                   display_turns: list[dict]) -> None:
    """Write the structured evening entry to the log + raw turns to the transcript."""
    d = date.fromisoformat(logical_day_str)
    _append_under_day(_month_file(config.LOG_DIR, d), d,
                      render_evening_entry(opened_at, block))
    _append_transcript(logical_day_str, opened_at, "evening", display_turns)


def render_morning_entry(opened_at: datetime, block: dict, oura: dict | None) -> str:
    """Render a validated morning block (+ optional Oura data) into a log entry."""
    o = oura or {}
    bits = [f"**Morning** — {opened_at.strftime('%H:%M')}"]
    if isinstance(block.get("energy"), int):
        bits.append(f"Energy {block['energy']}/10")
    slept = o.get("slept_hours") if o.get("slept_hours") is not None else block.get("slept_hours")
    if slept is not None:
        bits.append(f"slept {slept}h" + ("" if o.get("slept_hours") is not None else " (self-reported)"))
    if o.get("sleep_score") is not None:
        bits.append(f"sleep {o['sleep_score']}")
    if o.get("hrv") is not None:
        bits.append(f"HRV {o['hrv']}")
    if o.get("readiness") is not None:
        bits.append(f"readiness {o['readiness']}")
    rd = block.get("routine_done")
    if rd is not None:
        bits.append("morning routine: done" if rd else "morning routine: skipped")
    lines = [" · ".join(bits), f"First action: {block['first_action'].strip()}"]
    if block.get("mood"):
        lines.append(f"Mood: {block['mood'].strip()}")
    return "\n".join(lines)


def append_morning(logical_day_str: str, opened_at: datetime, block: dict,
                   oura: dict | None, display_turns: list[dict]) -> None:
    """Write the morning entry to the log + raw turns to the transcript."""
    d = date.fromisoformat(logical_day_str)
    _append_under_day(_month_file(config.LOG_DIR, d), d,
                      render_morning_entry(opened_at, block, oura))
    _append_transcript(logical_day_str, opened_at, "morning", display_turns)


def _atomic_write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def flip_commitments(set_on: str, done_flags: list, commitments: list) -> None:
    """In the `set_on` day's log entry, flip `- [ ]` → `- [x]` for completed commitments.

    Matches a commitment's text within that day's section. Idempotent (only flips
    unchecked lines) and atomic. The follow-through rate is then computable from the
    checkboxes in the log."""
    d = date.fromisoformat(set_on)
    path = _month_file(config.LOG_DIR, d)
    if not path.exists():
        return
    lines = path.read_text(encoding="utf-8").splitlines(keepends=True)
    header = _day_header(d)
    start = next((i for i, ln in enumerate(lines) if ln.startswith(header)), None)
    if start is None:
        return
    end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith("## ")), len(lines))
    done_texts = {c.get("text", "").strip()
                  for c, done in zip(commitments, done_flags) if done and c.get("text")}
    changed = False
    for i in range(start, end):
        ln = lines[i]
        if ln.lstrip().startswith("- [ ]") and any(t in ln for t in done_texts):
            lines[i] = ln.replace("- [ ]", "- [x]", 1)
            changed = True
    if changed:
        _atomic_write(path, "".join(lines))


def append_missed(logical_day_str: str, when: datetime, mode: str) -> None:
    """Record a missed check-in as explicit data in the log."""
    d = date.fromisoformat(logical_day_str)
    entry = f"**{mode.capitalize()} check-in missed** — {when.strftime('%H:%M')}"
    _append_under_day(_month_file(config.LOG_DIR, d), d, entry)


# --- Editable variant pools (e.g. opener rotations) ------------------------
def read_variants(filename: str) -> list[str]:
    """Read an editable prompt file of ``---``-separated variants (used for the
    randomised openers). Leading ``#`` comment lines are ignored. Missing file → ``[]``
    (the caller falls back to a built-in default), so this never raises on absence."""
    try:
        text = (config.PROMPT_DIR / filename).read_text(encoding="utf-8")
    except OSError:
        return []
    blocks: list[str] = []
    cur: list[str] = []
    for line in text.splitlines():
        if line.strip() == "---":
            blocks.append("\n".join(cur).strip())
            cur = []
        elif line.strip().startswith("#") and not cur:
            continue  # skip leading comment/instruction lines before a variant
        else:
            cur.append(line)
    blocks.append("\n".join(cur).strip())
    return [b for b in blocks if b]


# --- Weekly reviewer reads (source of truth = the log) ---------------------
def _iter_day_sections(text: str):
    """Yield ``(date, section_text)`` for each ``## YYYY-MM-DD (Day)`` block."""
    matches = list(_DAY_HEADER_RE.finditer(text))
    for i, mt in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        try:
            d = date.fromisoformat(mt.group(1))
        except ValueError:
            continue
        yield d, text[mt.start():end].rstrip()


def read_recent_days(n: int = 7, today: date | None = None) -> str:
    """Return the trailing ``n`` logical-day sections from the log, oldest first.

    Spans the month-file boundary when the window crosses it. This is what the
    weekly reviewer reads — the log is the single source of truth (transcripts are
    never read here)."""
    today = today or logical_day(now())
    wanted = {today - timedelta(days=i) for i in range(n)}
    sections: dict[date, str] = {}
    for (y, m) in {(d.year, d.month) for d in wanted}:
        path = _month_file(config.LOG_DIR, date(y, m, 1))
        if not path.exists():
            continue
        for d, body in _iter_day_sections(path.read_text(encoding="utf-8")):
            if d in wanted:
                sections[d] = body
    return "\n\n".join(sections[d] for d in sorted(sections)).strip()


def last_done_match_date(keywords, today: date | None = None, lookback: int = 30) -> date | None:
    """Most recent logical day (within ``lookback``) with a **completed** commitment whose text
    contains any of ``keywords`` (case-insensitive). Scans for a checked checkbox (`- [x]`) — the
    self-report 'last done' signal for the keystone-cadence engine. Returns the date, or ``None``."""
    today = today or logical_day(now())
    kws = [k.lower() for k in keywords]
    best: date | None = None
    for d, body in _iter_day_sections(read_recent_days(lookback, today)):
        for line in body.splitlines():
            ls = line.lstrip().lower()
            if ls.startswith("- [x]") and any(k in ls for k in kws):
                best = d if best is None else max(best, d)
                break
    return best


def _nn_class(body: str | None) -> str:
    """Classify a day's non-negotiable outcome from its log body:
    ``done`` | ``not_done`` | ``missed`` (evening missed) | ``none`` (no entry / no non-negotiable)."""
    if not body:
        return "none"
    for line in body.splitlines():
        if "(non-negotiable)" in line:
            return "done" if line.lstrip().startswith("- [x]") else "not_done"
    if "check-in missed" in body.lower():
        return "missed"
    return "none"


def _nn_mark(body: str | None) -> str:
    """A single day's non-negotiable status glyph for the consistency calendar."""
    return {"done": "✓", "not_done": "·", "missed": "✗", "none": "·"}[_nn_class(body)]


def reset_signal(today: date | None = None, window: int = 7,
                 miss_threshold: int = 3, skip_threshold: int = 3) -> dict | None:
    """Detect a 'bad streak' worth softening for (circuit-breaker / reset mode). Returns
    ``{"missed": n, "run": n}`` when triggered, else ``None``. Triggers if EITHER: the window holds
    ``>= miss_threshold`` missed evenings, OR the current run of consecutive missed non-negotiables
    (most-recent-first; a completed one breaks it, a no-plan day is skipped) is ``>= skip_threshold``.
    A soft, compassion-oriented heuristic — a false positive just means one extra gentle check-in."""
    if miss_threshold <= 0 and skip_threshold <= 0:
        return None
    today = today or logical_day(now())
    dates = [today - timedelta(days=i) for i in range(1, window + 1)]  # exclude today (not written yet)
    sections = dict(_iter_day_sections(read_recent_days(window + 1, today)))
    classes = {d: _nn_class(sections.get(d)) for d in dates}
    missed = sum(1 for d in dates if classes[d] == "missed")
    run = 0
    for d in sorted(dates, reverse=True):  # newest first
        c = classes[d]
        if c == "done":
            break
        if c in ("not_done", "missed"):
            run += 1
        # "none" (no plan / no entry): neither extends nor breaks the run
    triggered = ((miss_threshold > 0 and missed >= miss_threshold)
                 or (skip_threshold > 0 and run >= skip_threshold))
    return {"missed": missed, "run": run} if triggered else None


def streaks(today: date | None = None, lookback: int = 30) -> dict:
    """Honest non-negotiable streaks over the trailing ``lookback`` days (excludes today, not yet
    written). Returns ``{"current": n, "longest": n}`` where a streak is consecutive days whose
    non-negotiable was **done**; a not-done or missed day breaks it; a no-plan/rest day (``none``) is
    neutral — it neither extends nor breaks (same rule as :func:`reset_signal`'s run, so a snoozed sick
    day doesn't punish a streak). Deliberately conservative so the weekly only ever claims earned credit."""
    today = today or logical_day(now())
    dates = [today - timedelta(days=i) for i in range(1, lookback + 1)]
    sections = dict(_iter_day_sections(read_recent_days(lookback + 1, today)))
    classes_new_first = [_nn_class(sections.get(d)) for d in sorted(dates, reverse=True)]
    current = 0
    for c in classes_new_first:
        if c == "done":
            current += 1
        elif c in ("not_done", "missed"):
            break
        # "none": skip (neutral)
    longest = run = 0
    for c in reversed(classes_new_first):  # oldest first
        if c == "done":
            run += 1
            longest = max(longest, run)
        elif c in ("not_done", "missed"):
            run = 0
        # "none": skip (neutral) — don't reset the run
    return {"current": current, "longest": longest}


def consistency_calendar(today: date | None = None, days: int = 14, extra_rows=None) -> str:
    """A tiny aligned ASCII grid (oldest→newest) for the weekly review. The first row is
    non-negotiable follow-through from the log (✓ done · gap/none ✗ evening missed); each
    ``extra_rows`` entry ``(label, {iso_dates})`` adds a ✓/· row (e.g. strength, cycling).
    Single-width glyphs only, so it stays aligned in a Telegram <pre> block."""
    today = today or logical_day(now())
    dates = [today - timedelta(days=i) for i in range(days - 1, -1, -1)]
    sections = dict(_iter_day_sections(read_recent_days(days, today)))

    def row(label: str, marks: list[str]) -> str:
        return f"{label:<8} " + " ".join(marks)

    lines = [row("", [d.strftime("%a")[0] for d in dates]),
             row("non-neg", [_nn_mark(sections.get(d)) for d in dates])]
    for label, isoset in (extra_rows or []):
        lines.append(row(label[:8], ["✓" if d.isoformat() in isoset else "·" for d in dates]))
    return "\n".join(lines)


def sleep_history(today: date | None = None, lookback: int = 14) -> dict:
    """Map of ``iso_date -> slept_hours`` parsed from the log's morning entries in the window
    (`slept 6.3h`). Used for the multi-day sleep-debt signal; doesn't include today (not logged yet)."""
    today = today or logical_day(now())
    out: dict[str, float] = {}
    for d, body in _iter_day_sections(read_recent_days(lookback, today)):
        m = re.search(r"slept ([\d.]+)h", body)
        if m:
            out[d.isoformat()] = float(m.group(1))
    return out


def sleep_debt_run(today: date, today_hours, threshold: float, lookback: int = 14) -> int:
    """Length of the current run of consecutive short nights (<= ``threshold`` hours), most-recent
    first. ``today_hours`` is last night (freshly fetched/asked) if known; prior nights come from the
    log. The run stops at the first night over threshold or with no data."""
    hist = sleep_history(today, lookback)
    seq: list = [float(today_hours)] if today_hours is not None else []
    d = today - timedelta(days=1)
    for _ in range(lookback):
        seq.append(hist.get(d.isoformat()))
        d -= timedelta(days=1)
    run = 0
    for h in seq:
        if h is None or h > threshold:
            break
        run += 1
    return run


def summarize_week(text: str) -> str:
    """A one-line computed anchor over a week of log text — checkbox follow-through,
    non-negotiable hit rate, mean energy, missed check-ins. Grounds the reviewer in
    numbers it can't fudge; the prose judgement is the model's job."""
    lines = text.splitlines()
    done = sum(1 for l in lines if l.lstrip().startswith("- [x]"))
    todo = sum(1 for l in lines if l.lstrip().startswith("- [ ]"))
    total = done + todo
    nn = [l for l in lines if "(non-negotiable)" in l]
    nn_hit = sum(1 for l in nn if l.lstrip().startswith("- [x]"))
    energies = [int(m) for l in lines for m in re.findall(r"Energy (\d+)/10", l)]
    # Sleep duration ("slept 6.3h") and Oura sleep score ("sleep 75") from morning entries.
    slept = [float(m) for l in lines for m in re.findall(r"slept ([\d.]+)h", l)]
    scores = [int(m) for l in lines for m in re.findall(r"\bsleep (\d+)", l)]
    # Routine adherence (self-reported per check-in): "<morning|evening> routine: done|skipped".
    m_done = sum(1 for l in lines if "morning routine: done" in l)
    m_total = m_done + sum(1 for l in lines if "morning routine: skipped" in l)
    e_done = sum(1 for l in lines if "evening routine: done" in l)
    e_total = e_done + sum(1 for l in lines if "evening routine: skipped" in l)
    missed = sum(1 for l in lines if "check-in missed" in l.lower())
    parts = []
    if total:
        parts.append(f"commitments {done}/{total} done")
    if nn:
        parts.append(f"non-negotiable {nn_hit}/{len(nn)}")
    if m_total:
        parts.append(f"morning routine {m_done}/{m_total}")
    if e_total:
        parts.append(f"evening routine {e_done}/{e_total}")
    if energies:
        parts.append(f"mean energy {round(sum(energies) / len(energies), 1)}/10")
    if slept:
        parts.append(f"mean sleep {round(sum(slept) / len(slept), 1)}h")
        # longest run of consecutive short nights this week (slept is in chronological order)
        thr = config.SLEEP_DEBT_HOURS
        if thr > 0:
            maxrun = cur = 0
            for h in slept:
                cur = cur + 1 if h <= thr else 0
                maxrun = max(maxrun, cur)
            if maxrun >= config.SLEEP_DEBT_MIN_RUN:
                parts.append(f"{maxrun} short nights (≤{thr}h) in a row")
    if scores:
        parts.append(f"mean sleep score {round(sum(scores) / len(scores))}")
    if missed:
        parts.append(f"{missed} missed check-in(s)")
    return "; ".join(parts) if parts else "no commitments logged this week"


# --- Weekly memory (§29) ---------------------------------------------------
def save_weekly_review(today: date, text: str) -> None:
    """Archive a posted weekly review under a dated header so next week's reviewer can read it and
    track patterns across weeks. Most-recent-last; one section per review (a same-day re-run replaces
    that day's entry rather than duplicating it)."""
    sections: dict[date, str] = {}
    if config.WEEKLY_ARCHIVE_FILE.exists():
        for d, body in _iter_day_sections(config.WEEKLY_ARCHIVE_FILE.read_text(encoding="utf-8")):
            # strip the header line; keep just the review body
            sections[d] = body.split("\n", 1)[1].strip() if "\n" in body else ""
    sections[today] = text.strip()
    out = "\n\n".join(f"{_day_header(d)}\n{sections[d]}" for d in sorted(sections))
    _atomic_write(config.WEEKLY_ARCHIVE_FILE, out + "\n")


def last_weekly_review(before: date | None = None) -> str | None:
    """The most recent archived weekly review dated strictly before ``before`` (default: today, so a
    same-day re-run still reads the genuinely prior week, not itself). ``None`` if there is none."""
    if not config.WEEKLY_ARCHIVE_FILE.exists():
        return None
    cutoff = before or logical_day(now())
    best: tuple[date, str] | None = None
    for d, body in _iter_day_sections(config.WEEKLY_ARCHIVE_FILE.read_text(encoding="utf-8")):
        if d < cutoff and (best is None or d > best[0]):
            text = body.split("\n", 1)[1].strip() if "\n" in body else ""
            best = (d, text)
    return best[1] if best else None
