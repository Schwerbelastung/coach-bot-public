"""Keystone-cadence engine (§20).

Generalises the §19 strength nudge: a config-driven table of keystone habits
(``config.KEYSTONES``), each surfaced in the evening when it has lapsed. The
"last done" date is the more recent of HealthFit (an objective workout type) and
the log (a checked `- [x]` commitment matching keywords). Stdlib + config + the
two data modules only — no Telegram — so it imports cleanly for offline tests.

Gap rule (the subtle bit): ``_gap_days`` counts dates after the last-done date up
to today, counting only weekdays when ``exclude_weekends``. A keystone nudges when
a last-done date is found AND ``gap >= max_gap_days`` AND (the keystone allows
weekends OR today is a weekday) — so weekend-excluded keystones (e.g. deep work) never fire on
Sat/Sun and the weekend doesn't inflate the gap. A keystone with an enabled
*objective* source (HealthFit) also nudges on a trusted absence (nothing on record
in the lookback window); log-only keystones do not, to avoid false nags early on.
"""
from __future__ import annotations

from datetime import date, timedelta

import config
import healthfit
import store

LOOKBACK = 30  # days scanned for the most recent "done", and the drought figure reported


def _gap_days(last: date, today: date, exclude_weekends: bool) -> int:
    """Days in ``(last, today]``, counting only Mon–Fri when ``exclude_weekends``."""
    n, d = 0, last + timedelta(days=1)
    while d <= today:
        if not exclude_weekends or d.weekday() < 5:
            n += 1
        d += timedelta(days=1)
    return n


def _last_done(keystone: dict, today: date) -> date | None:
    """Most recent 'done' date from HealthFit (if the keystone has a match) and the log."""
    cands: list[date] = []
    match = keystone.get("healthfit_match")
    if match:
        hf = healthfit.last_type_date(match, today, LOOKBACK)
        if hf:
            cands.append(hf)
    keywords = keystone.get("log_keywords") or []
    if keywords:
        lg = store.last_done_match_date(keywords, today, LOOKBACK)
        if lg:
            cands.append(lg)
    return max(cands) if cands else None


def _has_objective_source(keystone: dict) -> bool:
    return bool(keystone.get("healthfit_match")) and healthfit.enabled()


def lapsed_keystones(today: date) -> list[dict]:
    """The keystones that have lapsed as of ``today``, most-overdue first.

    Each item: ``{"name": str, "gap": int, "known": bool}`` — ``known`` False means
    'nothing on record in the lookback window' (a trusted objective drought)."""
    out: list[dict] = []
    for ks in config.KEYSTONES:
        thr = ks.get("max_gap_days", 0)
        if thr <= 0:
            continue
        exclude = ks.get("exclude_weekends", False)
        if exclude and today.weekday() >= 5:
            continue  # don't nudge about a weekend-excluded keystone on Sat/Sun
        last = _last_done(ks, today)
        if last is not None:
            gap = _gap_days(last, today, exclude)
            if gap >= thr:
                out.append({"name": ks["name"], "gap": gap, "known": True})
        elif _has_objective_source(ks):
            out.append({"name": ks["name"], "gap": LOOKBACK, "known": False})
    out.sort(key=lambda k: k["gap"], reverse=True)
    return out
