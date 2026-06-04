"""Optional Oura health integration — sleep + readiness.

OAuth2 with a **single-use, rotating** refresh token: every exchange returns a new
refresh token and invalidates the old one, so we persist the new one each time
(to ``state/oura_token.json``). If Oura isn't configured, every call returns
``None`` and the morning falls back to asking sleep manually — so the bot is fully
usable (and shareable) without Oura.

The exact Oura v2 field names below should be confirmed on the first live run with
a real token; anything unexpected just yields ``None`` (feature degrades, never
crashes). The heavy ``httpx`` import is lazy so this module imports without it.
"""
from __future__ import annotations

import json
import logging
import os
import tempfile
from datetime import date, datetime, timedelta, timezone

import config

log = logging.getLogger("coach-bot.health")

_TOKEN_URL = "https://api.ouraring.com/oauth/token"
_API = "https://api.ouraring.com/v2/usercollection"
_access_token: str | None = None  # short-lived; cached in memory only


def enabled() -> bool:
    return bool(config.OURA_CLIENT_ID and config.OURA_CLIENT_SECRET and _refresh_token())


def _refresh_token() -> str | None:
    """Current refresh token — the rotated one on disk wins over the .env seed."""
    try:
        with open(config.OURA_TOKEN_FILE, encoding="utf-8") as f:
            tok = json.load(f).get("refresh_token")
            if tok:
                return tok
    except (FileNotFoundError, json.JSONDecodeError):
        pass
    return config.OURA_REFRESH_TOKEN


def _save_refresh_token(token: str) -> None:
    """Atomically persist the rotated refresh token (it's single-use)."""
    config.STATE_DIR.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=config.STATE_DIR, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump({"refresh_token": token}, f)
        os.replace(tmp, config.OURA_TOKEN_FILE)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def _new_access_token() -> str | None:
    import httpx

    rt = _refresh_token()
    if not rt:
        return None
    try:
        r = httpx.post(_TOKEN_URL, data={
            "grant_type": "refresh_token",
            "refresh_token": rt,
            "client_id": config.OURA_CLIENT_ID,
            "client_secret": config.OURA_CLIENT_SECRET,
        }, timeout=10.0)
        r.raise_for_status()
        data = r.json()
    except Exception:
        log.warning("Oura token refresh failed", exc_info=True)
        return None
    if data.get("refresh_token"):      # rotate: persist immediately
        _save_refresh_token(data["refresh_token"])
    return data.get("access_token")


def _docs(client, path: str, params: dict) -> list[dict]:
    r = client.get(f"{_API}/{path}", params=params)
    r.raise_for_status()
    return r.json().get("data", []) or []


def fetch_oura_sleep(day: date) -> dict | None:
    """Normalised sleep + readiness for the night ending ``day``, or ``None``.

    Keys (any may be missing): slept_hours, sleep_score, hrv, resting_hr, readiness.
    """
    global _access_token
    if not enabled():
        return None
    import httpx

    if _access_token is None:
        _access_token = _new_access_token()
    if _access_token is None:
        return None

    # Oura dates the detailed sleep record by the sleep PERIOD (which begins the
    # night before) and the dailies by their own `day`, so query a few days back
    # and take the most recent night rather than matching one exact date.
    params = {
        "start_date": (day - timedelta(days=2)).isoformat(),
        "end_date": (day + timedelta(days=1)).isoformat(),
    }
    try:
        with httpx.Client(timeout=10.0,
                          headers={"Authorization": f"Bearer {_access_token}"}) as c:
            try:
                sleep = _docs(c, "sleep", params)
            except httpx.HTTPStatusError as e:
                if e.response.status_code != 401:
                    raise
                _access_token = _new_access_token()        # token expired → refresh once
                if _access_token is None:
                    return None
                c.headers["Authorization"] = f"Bearer {_access_token}"
                sleep = _docs(c, "sleep", params)
            daily_sleep = _docs(c, "daily_sleep", params)
            readiness = _docs(c, "daily_readiness", params)
    except Exception:
        log.warning("Oura fetch failed", exc_info=True)
        return None

    return _normalise(sleep, daily_sleep, readiness,
                      now=datetime.now(timezone.utc),
                      freshness_hours=config.OURA_FRESHNESS_HOURS)


def _parse_dt(s: str | None):
    try:
        return datetime.fromisoformat(s) if s else None
    except (TypeError, ValueError):
        return None


def _normalise(sleep: list[dict], daily_sleep: list[dict], readiness: list[dict],
               now: datetime | None = None, freshness_hours: int = 0) -> dict | None:
    # Most recent main sleep (Oura `day` is an ISO string, so max() = latest).
    longs = [s for s in sleep if s.get("type") == "long_sleep"] or sleep
    night = max((s for s in longs if s.get("day")), key=lambda s: s["day"], default=None)

    # Staleness guard: if the most recent night ENDED more than `freshness_hours` ago, the ring
    # hasn't uploaded last night yet — return None (the morning asks manually) rather than silently
    # presenting the prior night's numbers as if they were last night's. Fail OPEN if the timestamp
    # is missing/unparseable (keep good data; don't hide it on a field rename).
    if night and now is not None and freshness_hours > 0:
        end = _parse_dt(night.get("bedtime_end"))
        if end is not None and (now - end) > timedelta(hours=freshness_hours):
            log.info("Oura sleep looks stale (ended %s, >%dh ago) — asking sleep manually.",
                     night.get("bedtime_end"), freshness_hours)
            return None

    def _score(docs):
        scored = [d for d in docs if d.get("day") and d.get("score") is not None]
        return max(scored, key=lambda d: d["day"])["score"] if scored else None

    out: dict = {}
    if night:
        if night.get("total_sleep_duration"):
            out["slept_hours"] = round(night["total_sleep_duration"] / 3600, 1)
        out["hrv"] = night.get("average_hrv")
        out["resting_hr"] = night.get("lowest_heart_rate")
    out["sleep_score"] = _score(daily_sleep)
    out["readiness"] = _score(readiness)

    out = {k: v for k, v in out.items() if v is not None}
    return out or None
