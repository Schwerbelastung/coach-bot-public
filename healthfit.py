"""Optional HealthFit workout integration — cardio + strength (GymBook etc.) and the rest.

HealthFit (iOS) auto-exports one file per workout to a folder (e.g. a synced Dropbox or
iCloud folder; point ``HEALTHFIT_DIR`` at it). The filename
already encodes everything the coach needs —
``YYYY-MM-DD-HHMMSS-<Type>-<App>.<ext>`` (e.g.
``2026-06-02-124508-Strength Training-GymBook.csv``) — so we read **date, time, type,
and source app straight from the name**, which works for both ``.csv`` and ``.fit``
without a binary FIT parser. When the file is a CSV (HealthFit's track export:
``Time;…;Heart Rate (bpm);…;Since start (second)`` rows), we additionally derive
**duration** and **average heart rate** from the rows; FIT files just lack that detail.

Like Oura, this is **optional**: no ``HEALTHFIT_DIR`` (or a missing/empty folder) →
every call returns ``[]`` and the coach simply doesn't mention workouts. Never raises.
"""
from __future__ import annotations

import logging
import re
from datetime import date, datetime, timedelta
from pathlib import Path

import config

log = logging.getLogger("coach-bot.healthfit")

# YYYY-MM-DD-HHMMSS-<rest>.<csv|fit>, where <rest> is "<Type>-<App>".
_NAME_RE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})-(\d{2})(\d{2})(\d{2})-(.+)\.(csv|fit)$")


def enabled() -> bool:
    return bool(config.HEALTHFIT_DIR and Path(config.HEALTHFIT_DIR).is_dir())


def _parse_name(name: str) -> dict | None:
    """Pull ``date, time, type, source`` out of a HealthFit export filename."""
    m = _NAME_RE.match(name)
    if not m:
        return None
    y, mo, d, hh, mm, ss, rest, ext = m.groups()
    try:
        day = date(int(y), int(mo), int(d))
    except ValueError:
        return None
    wtype, _, source = rest.rpartition("-")  # last '-' splits Type from App
    return {
        "date": day.isoformat(),
        "time": f"{hh}:{mm}",
        "type": (wtype or rest).strip(),
        "source": source.strip(),
        "ext": ext,
    }


def _enrich_csv(path: Path) -> dict:
    """Derive ``duration_min`` (first→last timestamp) and ``avg_hr`` from a CSV's rows.

    Best-effort: any parse trouble just yields a smaller dict (never raises)."""
    try:
        rows = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return {}
    if len(rows) < 3:
        return {}
    header = rows[0].split(";")
    iso_i = header.index("ISO8601") if "ISO8601" in header else 2
    hr_i = next((i for i, h in enumerate(header) if h.startswith("Heart Rate")), None)

    times: list[str] = []
    hrs: list[int] = []
    for line in rows[1:]:
        cols = line.split(";")
        if len(cols) > iso_i and cols[iso_i].strip():
            times.append(cols[iso_i].strip())
        if hr_i is not None and len(cols) > hr_i and cols[hr_i].strip():
            try:
                hrs.append(int(cols[hr_i]))
            except ValueError:
                pass

    out: dict = {}
    if len(times) >= 2:
        try:
            secs = (datetime.fromisoformat(times[-1])
                    - datetime.fromisoformat(times[0])).total_seconds()
            if secs > 0:
                out["duration_min"] = round(secs / 60)
        except ValueError:
            pass
    if hrs:
        out["avg_hr"] = round(sum(hrs) / len(hrs))
    return out


def workouts_in_range(start: date, end: date) -> list[dict]:
    """All workouts with a filename date in ``[start, end]`` (inclusive), oldest first.

    CSVs are enriched with duration + avg HR; FIT entries carry name data only. Returns
    ``[]`` if HealthFit isn't configured or the folder is empty/unreadable."""
    if not enabled():
        return []
    try:
        names = list(Path(config.HEALTHFIT_DIR).iterdir())
    except OSError:
        log.warning("HealthFit dir unreadable", exc_info=True)
        return []
    # Dedup: HealthFit may export both a .csv and a .fit for the same workout. Key on the
    # identity in the filename and keep the richest (the enriched CSV wins over the FIT).
    by_key: dict[tuple, dict] = {}
    for p in names:
        if not p.is_file():
            continue
        meta = _parse_name(p.name)
        if meta is None or not (start.isoformat() <= meta["date"] <= end.isoformat()):
            continue
        if meta["ext"] == "csv":
            meta.update(_enrich_csv(p))
        meta.pop("ext", None)
        key = (meta["date"], meta["time"], meta["type"], meta["source"])
        if key not in by_key or ("duration_min" in meta and "duration_min" not in by_key[key]):
            by_key[key] = meta
    return sorted(by_key.values(), key=lambda w: (w["date"], w["time"]))


def workouts_on(day: date) -> list[dict]:
    """Workouts logged on ``day`` (convenience for the evening cross-check)."""
    return workouts_in_range(day, day)


def last_type_date(match: str, today: date, lookback: int = 30) -> date | None:
    """Most recent date (within ``lookback`` days) of a workout whose type contains ``match``
    (case-insensitive), or ``None``. Objective 'last done' signal for the keystone-cadence engine
    (e.g. ``match='strength'`` → GymBook 'Strength Training')."""
    m = match.lower()
    hits = [w for w in workouts_in_range(today - timedelta(days=lookback), today)
            if m in w["type"].lower()]
    if not hits:
        return None
    return date.fromisoformat(max(w["date"] for w in hits))


def describe(workouts: list[dict]) -> str:
    """One line per workout for prompt context, e.g.
    ``Strength Training (GymBook) at 12:45 — 63 min, avg HR 132``."""
    lines = []
    for w in workouts:
        bits = f"{w['type']} ({w['source']}) at {w['time']}"
        extra = []
        if w.get("duration_min"):
            extra.append(f"{w['duration_min']} min")
        if w.get("avg_hr"):
            extra.append(f"avg HR {w['avg_hr']}")
        if extra:
            bits += " — " + ", ".join(extra)
        lines.append(bits)
    return "\n".join(lines)
