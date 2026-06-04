"""Claude logic: assemble the system prompt + transcript, call the API, and
extract the structured end-block.

Pure-ish — no Telegram, no scheduling. The ``anthropic`` import is lazy so this
module imports cleanly without the package installed (handy for offline tests of
the pure parsing/validation helpers below).
"""
from __future__ import annotations

import json
import re

import config

def _block_re(tag: str):
    """Regex for the last fenced ```<tag> … ``` block (coach-data / coach-morning)."""
    return re.compile(r"```" + re.escape(tag) + r"\s*\n(.*?)\n```", re.DOTALL)

_client = None


def _get_client():
    """Lazily construct a shared AsyncAnthropic client (keeps import side-effect free)."""
    global _client
    if _client is None:
        from anthropic import AsyncAnthropic

        _client = AsyncAnthropic(api_key=config.ANTHROPIC_API_KEY)
    return _client


async def reply(system_prompt: str, turns: list[dict], model: str,
                max_tokens: int | None = None) -> str:
    """Send the full transcript to Claude and return the assistant's text.

    The stable persona goes in the ``system`` block with ``cache_control`` so it
    can be cached across the turns of a check-in. (A persona under the model's
    cache minimum — 2048 tokens on Sonnet 4.6 — simply won't cache; harmless.)
    The API is stateless, so ``turns`` (the running transcript) is the memory.
    ``max_tokens`` defaults to the daily ceiling; the weekly review passes a
    larger one.
    """
    client = _get_client()
    resp = await client.messages.create(
        model=model,
        max_tokens=max_tokens or config.MAX_TOKENS,
        system=[{
            "type": "text",
            "text": system_prompt,
            "cache_control": {"type": "ephemeral"},
        }],
        messages=turns,
    )
    return "".join(b.text for b in resp.content if b.type == "text").strip()


def extract_block(text: str, tag: str = "coach-data") -> tuple[str, dict | None]:
    """Return ``(display_text, parsed_block_or_None)`` for the last ```<tag> fence.

    The block is parsed as JSON and stripped from the display text. Invalid JSON is
    treated as "no block" so a malformed emission never crashes the handler.
    """
    matches = list(_block_re(tag).finditer(text))
    if not matches:
        return text.strip(), None
    m = matches[-1]
    try:
        block = json.loads(m.group(1))
    except json.JSONDecodeError:
        return text.strip(), None
    display = (text[: m.start()] + text[m.end():]).strip()
    return display, block


def _norm_hhmm(value) -> str | None:
    """Normalise a clock time to zero-padded 24h ``HH:MM``, or ``None`` if not a valid time."""
    m = re.fullmatch(r"\s*(\d{1,2}):(\d{2})\s*", str(value or ""))
    if not m:
        return None
    h, mi = int(m.group(1)), int(m.group(2))
    return f"{h:02d}:{mi:02d}" if 0 <= h < 24 and 0 <= mi < 60 else None


def validate_evening_block(block: dict) -> dict:
    """Normalise a parsed evening block; raise ValueError if unusable.

    Lenient on purpose: clamps energy to 1–10, drops empty commitments, and
    guarantees exactly one non-negotiable (promote the first if none flagged,
    keep the first if several).
    """
    if not isinstance(block, dict):
        raise ValueError("end-block is not an object")

    commitments: list[dict] = []
    for c in block.get("commitments") or []:
        if isinstance(c, dict) and str(c.get("text", "")).strip():
            external = bool(c.get("external", False))
            commitments.append({
                "text": str(c["text"]).strip(),
                "external": external,
                "non_negotiable": (not external) and bool(c.get("non_negotiable", False)),
                "when": str(c.get("when", "")).strip() or None,  # implementation-intention cue
                "at": _norm_hhmm(c.get("at")),  # optional clock time → a 5-min-before reminder
            })
    if not commitments:
        raise ValueError("no commitments in end-block")

    # The non-negotiable rule applies only to discretionary (non-external) items;
    # scheduled/external commitments are tracked but are never "the non-negotiable".
    discretionary = [c for c in commitments if not c["external"]]
    flagged = [c for c in discretionary if c["non_negotiable"]]
    if discretionary and not flagged:
        discretionary[0]["non_negotiable"] = True
    elif len(flagged) > 1:
        seen = False
        for c in discretionary:
            if c["non_negotiable"]:
                if seen:
                    c["non_negotiable"] = False
                seen = True

    try:
        energy = max(1, min(10, int(block.get("energy"))))
    except (TypeError, ValueError):
        energy = None

    yd = block.get("yesterday_done")
    yesterday_done = [bool(x) for x in yd] if isinstance(yd, list) else []
    rd = block.get("routine_done")
    nr = block.get("notes_resolved")
    notes_resolved = [str(x) for x in nr if str(x).strip()] if isinstance(nr, list) else []
    return {
        "energy": energy,
        "today": str(block.get("today", "")).strip(),
        "commitments": commitments,
        "yesterday_done": yesterday_done,
        "routine_done": rd if isinstance(rd, bool) else None,
        "notes_resolved": notes_resolved,
    }


def validate_morning_block(block: dict) -> dict:
    """Normalise a parsed morning block; raise ValueError if unusable.

    `first_action` is required; energy clamped 1–10; `slept_hours` optional (used
    only when there's no Oura data); `ritual` defaults to not-confirmed.
    """
    if not isinstance(block, dict):
        raise ValueError("morning block is not an object")
    first_action = str(block.get("first_action", "")).strip()
    if not first_action:
        raise ValueError("no first_action in morning block")

    try:
        energy = max(1, min(10, int(block.get("energy"))))
    except (TypeError, ValueError):
        energy = None
    try:
        slept = round(float(block.get("slept_hours")), 1)
    except (TypeError, ValueError):
        slept = None

    ritual = block.get("ritual") or {}
    rd = block.get("routine_done")
    return {
        "energy": energy,
        "slept_hours": slept,
        "mood": str(block.get("mood", "")).strip() or None,
        "first_action": first_action,
        "ritual": {"alarm": bool(ritual.get("alarm")), "music": bool(ritual.get("music"))},
        "routine_done": rd if isinstance(rd, bool) else None,
    }
