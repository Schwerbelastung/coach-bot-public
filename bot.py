"""coach-bot — the single always-on process.

- Evening "contract" (Slice 1) + scheduled evening loop (Slice 2): the 23:00 ping,
  02:00 backstop, 02:45 miss-logger.
- Morning activation loop (Slice 3): self-initiated `/morning` with optional Oura
  sleep context, a 13:00 backstop, and a generalised stale-state self-heal.
- Weekly reviewer (Slice 5): the blunt one — a Sunday-evening one-way reflection
  over the trailing week of the log (Opus), plus a manual `/weekly` trigger.

One in-process app (launchd supervises it on the Mac).
"""
from __future__ import annotations

import asyncio
import logging
import random
from datetime import date, datetime, timedelta, time as dtime

from telegram import Update
from telegram.constants import ChatAction, ParseMode
from telegram.ext import (
    Application,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

import cadence
import coach
import config
import health
import healthfit
import store

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
log = logging.getLogger("coach-bot")

CLOSE_INSTRUCTION = (
    "(The user typed /done. If today is accounted for and tomorrow's plan is set, "
    "close out now: a brief warm sign-off followed by the coach-data block.)"
)
MORNING_CLOSE_INSTRUCTION = (
    "(The user typed /done. Close out the morning now: name the single first physical "
    "action, confirm the alarm/music, and emit the coach-morning block.)"
)


# --- Access gate -----------------------------------------------------------
async def _bootstrap_or_reject(update: Update) -> bool:
    """Return True if the caller should stop (handled here or unauthorized)."""
    chat = update.effective_chat
    if chat is None:
        return True
    if config.CHAT_ID is None:
        log.warning("No TELEGRAM_CHAT_ID set. Incoming chat id = %s", chat.id)
        await update.effective_message.reply_text(
            f"Your chat id is {chat.id}.\nPut it in .env as TELEGRAM_CHAT_ID and restart me."
        )
        return True
    if chat.id != config.CHAT_ID:
        log.info("Ignoring message from unauthorized chat %s", chat.id)
        return True
    return False


# --- Opening check-ins -----------------------------------------------------
def _open_evening(now: datetime, workouts: list | None = None,
                  lapsed: list | None = None) -> dict:
    """Build + persist a fresh evening check-in state; return it."""
    prev = store.load_state()
    state = {
        "mode": "evening",
        "logical_day": store.logical_day(now).isoformat(),
        "opened_at": now.isoformat(),
        "turns": [],
        "last_completed": prev.get("last_completed", {}),
        "active_plan": prev.get("active_plan"),
        "context": {"review_plan": prev.get("active_plan"), "workouts": workouts or [],
                    "cadence": lapsed or [], "notes": store.load_notes(),
                    "reset": _reset_signal()},
        "opener": _pick_evening_opener(),
    }
    store.save_state(state)
    return state


def _evening_health(day) -> tuple[list, list]:
    """Off-thread bundle: today's workouts (for cross-check + hype) and lapsed keystones."""
    return healthfit.workouts_on(day), cadence.lapsed_keystones(day)


def _open_morning(now: datetime, sleep: dict | None) -> dict:
    """Build + persist a fresh morning check-in state (with fetched sleep)."""
    prev = store.load_state()
    plan = prev.get("active_plan")
    opener = _morning_opener(sleep, plan)
    state = {
        "mode": "morning",
        "logical_day": store.logical_day(now).isoformat(),
        "opened_at": now.isoformat(),
        "turns": [],
        "last_completed": prev.get("last_completed", {}),
        "active_plan": plan,
        "context": {"sleep": sleep, "plan": plan, "reset": _reset_signal(),
                    "sleep_debt": _sleep_debt(store.logical_day(now), (sleep or {}).get("slept_hours"))},
        "opener": opener,
    }
    store.save_state(state)
    return state


def _non_negotiable(plan: dict | None) -> str | None:
    for c in (plan or {}).get("commitments", []):
        if c.get("non_negotiable"):
            return c.get("text")
    return None


def _pick_evening_opener() -> str:
    """A random evening opener from the editable pool (falls back to the static one)."""
    variants = store.read_variants("evening_openers.md")
    return random.choice(variants) if variants else config.EVENING_OPENER


def _morning_opener(sleep: dict | None, plan: dict | None) -> str:
    if sleep:
        bits = []
        if sleep.get("slept_hours") is not None:
            bits.append(f"slept {sleep['slept_hours']}h")
        if sleep.get("sleep_score") is not None:
            bits.append(f"score {sleep['sleep_score']}")
        if sleep.get("readiness") is not None:
            bits.append(f"readiness {sleep['readiness']}")
        sleep_clause = ("Oura: " + ", ".join(bits) + ".") if bits else "Morning."
    else:
        sleep_clause = "How'd you sleep?"
    nn = _non_negotiable(plan)
    plan_clause = f" Yesterday's non-negotiable: {nn}." if nn else ""
    default = f"Morning. {sleep_clause}{plan_clause} Energy, 1–10?"
    # Vary the opening line from the editable pool; fall back if absent/malformed.
    variants = store.read_variants("morning_openers.md")
    if not variants:
        return default
    try:
        return random.choice(variants).format(sleep=sleep_clause, plan=plan_clause)
    except (KeyError, IndexError, ValueError):
        return default


def _sleep_debt(today, today_hours) -> dict | None:
    """Multi-day sleep-debt signal: a run of consecutive short nights (last night + the log)."""
    thr = config.SLEEP_DEBT_HOURS
    if thr <= 0:
        return None
    run = store.sleep_debt_run(today, today_hours, thr)
    return {"run": run, "threshold": thr} if run >= config.SLEEP_DEBT_MIN_RUN else None


def _render_sleep_debt(context: dict | None) -> str:
    sd = (context or {}).get("sleep_debt")
    if not sd:
        return ""
    return (f"# Sleep debt\nThat's about {sd['run']} short nights in a row now (≤{sd['threshold']}h "
            "of actual sleep) — a multi-day deficit is building. Shrink today's ask to just the one "
            "non-negotiable, with compassion, and only if it lands naturally, gently note the short "
            "nights are stacking up. Frame it around **duration and recovery — never bedtime or "
            "'sleep earlier'** (a deliberately late sleep schedule is a choice, not a flaw).")


def _render_morning_context(context: dict | None) -> str:
    context = context or {}
    sleep, plan = context.get("sleep"), context.get("plan")
    lines = ["# This morning's context"]
    if sleep:
        s = []
        if sleep.get("slept_hours") is not None:
            s.append(f"slept {sleep['slept_hours']}h")
        if sleep.get("sleep_score") is not None:
            s.append(f"sleep score {sleep['sleep_score']}")
        if sleep.get("hrv") is not None:
            s.append(f"HRV {sleep['hrv']}")
        if sleep.get("resting_hr") is not None:
            s.append(f"resting HR {sleep['resting_hr']}")
        if sleep.get("readiness") is not None:
            s.append(f"readiness {sleep['readiness']}")
        lines.append("Sleep (Oura): " + ", ".join(s) + ". Already known — don't ask about sleep.")
    else:
        lines.append("Sleep: no data — ask how long he slept and capture the hours in the block.")
    has_cue = False
    if plan and plan.get("commitments"):
        lines.append("Yesterday's plan (the non-negotiable is the target):")
        for c in plan["commitments"]:
            tag = ("(non-negotiable) " if c.get("non_negotiable")
                   else "(scheduled) " if c.get("external") else "")
            cue = (c.get("when") or "").strip()
            parts = ([f"at {c['at']}"] if (c.get("at") or "").strip() else []) + ([cue] if cue else [])
            cue_suffix = f"  [{'; '.join(parts)}]" if parts else ""
            has_cue = has_cue or bool(parts)
            lines.append(f"- {tag}{c.get('text', '')}{cue_suffix}")
        if has_cue:
            lines.append("Bracketed info is what he pinned last night — a clock time ('at 14:00', for "
                         "which he'll get a reminder) and/or a when/where cue. Build the first physical "
                         "action AND the alarm timing around it (e.g. 'right after coffee, at the desk').")
    else:
        lines.append("No prior plan on record — help him pick one concrete first action.")
    return "\n".join(lines)


def _render_evening_review(context: dict | None) -> str:
    plan = (context or {}).get("review_plan")
    if not plan or not plan.get("commitments"):
        return "# Yesterday\nNo prior plan on record — just account for today and set tomorrow's."
    lines = ["# Yesterday's commitments to review",
             "(report each as true/false in `yesterday_done`, in THIS order):"]
    for i, c in enumerate(plan["commitments"]):
        tag = ("(non-negotiable) " if c.get("non_negotiable")
               else "(scheduled) " if c.get("external") else "")
        lines.append(f"{i + 1}. {tag}{c.get('text', '')}")
    return "\n".join(lines)


def _render_evening_workouts(context: dict | None) -> str:
    """Today's HealthFit workouts, for cross-checking against the day's commitments — plus
    earned, data-grounded hype on a real training day (>= EXERCISE_HYPE_MINUTES total, or any
    strength session). This is honest credit for objective effort, not flattery (binding §2)."""
    workouts = (context or {}).get("workouts") or []
    if not workouts:
        return ""
    block = ("# Today's workouts (HealthFit — already recorded, objective)\n"
             + healthfit.describe(workouts)
             + "\nCross-check these against what he committed to / claims. They confirm a session "
               "happened — credit it; or gently note a gap if a planned workout isn't here.")
    total = sum(w.get("duration_min") or 0 for w in workouts)
    has_strength = any("strength" in (w.get("type") or "").lower() for w in workouts)
    reasons = []
    if config.EXERCISE_HYPE_MINUTES > 0 and total >= config.EXERCISE_HYPE_MINUTES:
        reasons.append(f"{total} min of exercise today")
    if has_strength:
        reasons.append("a strength workout")
    if reasons:
        block += ("\n\nThis is a real training day — " + " and ".join(reasons) + ". Genuinely "
                  "hype him up for it: lead with it, be warm and specific. It's earned (the data "
                  "shows it), so this is honest credit for real effort, NOT inflated praise.")
    return block


def _reset_signal() -> dict | None:
    """Bad-streak check for circuit-breaker / reset mode (read from the log)."""
    return store.reset_signal(store.logical_day(store.now()), config.RESET_WINDOW_DAYS,
                              config.RESET_MISS_THRESHOLD, config.RESET_SKIP_THRESHOLD)


def _render_reset(context: dict | None) -> str:
    """When a bad streak is detected, override the usual register with a gentle reset."""
    r = (context or {}).get("reset")
    if not r:
        return ""
    bits = []
    if r.get("missed"):
        bits.append(f"{r['missed']} missed evening check-in(s) lately")
    if r.get("run"):
        bits.append(f"{r['run']} day(s) the non-negotiable didn't happen, back to back")
    why = "; ".join(bits) or "a rough stretch"
    return ("# Reset mode (IMPORTANT — overrides your usual register)\n"
            f"It's been a rough patch ({why}). This is the protective beat. **Drop the full accounting "
            "and all pressure.** Don't run through the misses, don't pile on, don't push cadence nudges "
            "or a big plan. Acknowledge the hard stretch with warmth and zero judgment, make clear that "
            "it's okay and normal, and offer a clean restart built around ONE tiny, almost-trivial win. "
            "Get him a single small yes, then stop. The goal is simply that he doesn't close Telegram — "
            "gentleness now beats accountability.")


def _render_cadence_nudges(context: dict | None) -> str:
    """Keystone habits that have lapsed (e.g. strength, deep work), most overdue first."""
    lapsed = (context or {}).get("cadence") or []
    if not lapsed:
        return ""
    lines = ["# Cadence nudges (keystone habits that have lapsed — most overdue first)"]
    for k in lapsed:
        if k.get("known"):
            lines.append(f"- {k['name']}: last done {k['gap']} days ago")
        else:
            lines.append(f"- {k['name']}: none on record in the last {k['gap']} days")
    lines.append("Weave the TOP one into tomorrow's plan as the non-negotiable — warmly ('tomorrow's "
                 "the day'), not a scolding. A second lapsed keystone can be a discretionary item or "
                 "just a mention; keep the plan ≤3 with exactly ONE non-negotiable.")
    return "\n".join(lines)


# --- Commands --------------------------------------------------------------
async def start_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if await _bootstrap_or_reject(update):
        return
    await update.effective_message.reply_text(
        "Coach is running.\n/evening — close out the day.\n/morning — set today's first move.\n"
        "/note <thing> — capture a to-do for later (I'll raise it at the next evening); /notes lists them.\n"
        "/weekly — the blunt weekly review on demand.\n"
        "/accountability [who] — draft an honest status to send a real person (advisor/friend).\n"
        "/snooze [N] — go quiet for N sick/rest days (no misses logged); /snooze off resumes.\n"
        "/done — if I don't wrap up cleanly."
    )


async def evening_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if await _bootstrap_or_reject(update):
        return
    now = store.now()
    workouts, lapsed = await asyncio.to_thread(_evening_health, store.logical_day(now))
    state = _open_evening(now, workouts, lapsed)
    log.info("Evening check-in opened (manual) for %s (%d workout(s), lapsed=%s)",
             state["logical_day"], len(workouts), [k["name"] for k in lapsed])
    await update.effective_message.reply_text(state["opener"])


async def morning_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if await _bootstrap_or_reject(update):
        return
    now = store.now()
    sleep = await asyncio.to_thread(health.fetch_oura_sleep, store.logical_day(now))
    state = _open_morning(now, sleep)
    log.info("Morning check-in opened for %s (oura=%s)", state["logical_day"], bool(sleep))
    await update.effective_message.reply_text(state["opener"])


def _note_age(day_iso: str, today: date) -> str:
    try:
        age = (today - date.fromisoformat(day_iso)).days
    except (TypeError, ValueError):
        return "recently"
    return "today" if age <= 0 else ("yesterday" if age == 1 else f"{age} days ago")


def _render_notes(context: dict | None) -> str:
    """Open /note captures, for the evening to triage into tomorrow's plan."""
    notes = (context or {}).get("notes") or []
    if not notes:
        return ""
    today = store.logical_day(store.now())
    lines = ["# Open notes to triage (he captured these via /note — raise them while you plan tomorrow)"]
    for n in notes:
        lines.append(f"- [{n['id']}] {n['text']} (parked {_note_age(n.get('day', ''), today)})")
    lines.append("For each: offer to turn it into a commitment for tomorrow, keep it parked, or drop "
                 "it. List every note you ACTED ON (converted OR dropped) by id in `notes_resolved`; "
                 "leave anything still pending OUT so it resurfaces next time. Don't dwell — a quick pass.")
    return "\n".join(lines)


async def note_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """/note <text> — capture a task/idea for later (resurfaced at the next evening). No text → list."""
    if await _bootstrap_or_reject(update):
        return
    raw = update.effective_message.text or ""
    parts = raw.split(maxsplit=1)
    text = parts[1].strip() if len(parts) > 1 else ""
    if not text:
        await _list_notes(update)
        return
    store.add_note(text)
    await update.effective_message.reply_text("📝 Noted. I'll bring it up at the next evening check-in.")


async def notes_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """/notes — show the open capture inbox."""
    if await _bootstrap_or_reject(update):
        return
    await _list_notes(update)


async def _list_notes(update: Update) -> None:
    notes = store.load_notes()
    if not notes:
        await update.effective_message.reply_text("No open notes. /note <thing> to capture one.")
        return
    today = store.logical_day(store.now())
    lines = ["📝 Open notes:"]
    for n in notes:
        lines.append(f"• {n['text']} ({_note_age(n.get('day', ''), today)})")
    await update.effective_message.reply_text("\n".join(lines))


async def snooze_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """/snooze [N] — go quiet for N rest/sick days (default 1, today only): no pings, no backstops, no
    weekly, and those days are NOT logged as misses (so they don't feed reset mode or break a streak).
    Manual /evening and /morning still work. `/snooze off` resumes early."""
    if await _bootstrap_or_reject(update):
        return
    raw = (update.effective_message.text or "").split(maxsplit=1)
    arg = raw[1].strip().lower() if len(raw) > 1 else ""
    today = store.logical_day(store.now())
    if arg in ("off", "resume", "end", "stop"):
        if store.is_snoozed():
            store.clear_snooze()
            await update.effective_message.reply_text(
                "☀️ Welcome back — snooze off. Normal check-ins resume from tonight.")
        else:
            await update.effective_message.reply_text("Not snoozed — nothing to resume.")
        return
    n = 1
    if arg:
        try:
            n = int(arg)
        except ValueError:
            await update.effective_message.reply_text(
                "Usage: /snooze [days] — e.g. /snooze 3 for three rest days, or /snooze off to resume.")
            return
    if n < 1:
        await update.effective_message.reply_text(
            "Usage: /snooze [days] — e.g. /snooze 3 for three rest days, or /snooze off to resume.")
        return
    n = min(n, config.SNOOZE_MAX_DAYS)
    until = today + timedelta(days=n - 1)
    store.set_snooze(until, start=today)
    # %-d isn't portable on Windows, so build the date plainly.
    span = "today" if n == 1 else f"{n} days (through {until.strftime('%a')} {until.day} {until.strftime('%b')})"
    await update.effective_message.reply_text(
        f"🤒 Snoozed for {span}. I'll go quiet — no pings, and these days won't count as misses or "
        "break your streak. Manual /evening and /morning still work; /snooze off whenever you're back.")


async def weekly_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Manually trigger the weekly review (also handy for tuning prompts/weekly.md)."""
    if await _bootstrap_or_reject(update):
        return
    await update.effective_message.reply_text("Pulling the week together…")
    await _post_weekly(context.bot, update.effective_chat.id)


async def accountability_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """/accountability [who] — draft an honest, copy-pasteable status message from the log for the user
    to send to a real person (manager/mentor/friend). Routes to HUMAN accountability (§31). The optional
    argument names the recipient and shapes the tone (e.g. `/accountability manager`)."""
    if await _bootstrap_or_reject(update):
        return
    raw = (update.effective_message.text or "").split(maxsplit=1)
    who = raw[1].strip() if len(raw) > 1 else ""
    await update.effective_message.reply_text("Drafting an honest status from the log…")
    await _post_accountability(context.bot, update.effective_chat.id, who)


async def done_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if await _bootstrap_or_reject(update):
        return
    state = store.load_state()
    mode = state.get("mode")
    if mode == "evening" and state.get("turns"):
        await _run_evening_turn(update, state,
                                state["turns"] + [{"role": "user", "content": CLOSE_INSTRUCTION}],
                                closing=True)
    elif mode == "morning" and state.get("turns"):
        await _run_morning_turn(update, state,
                                state["turns"] + [{"role": "user", "content": MORNING_CLOSE_INSTRUCTION}],
                                closing=True)
    else:
        await update.effective_message.reply_text(
            "Nothing to wrap up yet. /evening or /morning to start one."
        )


async def on_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if await _bootstrap_or_reject(update):
        return
    state = store.load_state()
    mode = state.get("mode")
    text = update.effective_message.text or ""
    if mode == "evening":
        state["turns"].append({"role": "user", "content": text})
        await _run_evening_turn(update, state, state["turns"], closing=False)
    elif mode == "morning":
        state["turns"].append({"role": "user", "content": text})
        await _run_morning_turn(update, state, state["turns"], closing=False)
    else:
        await update.effective_message.reply_text(
            "No check-in is open. /evening to close the day, or /morning to start one."
        )


# --- Turn handling ---------------------------------------------------------
async def _typing(update: Update) -> None:
    try:
        await update.effective_chat.send_action(ChatAction.TYPING)
    except Exception:  # best-effort
        pass


async def _api_or_hiccup(update: Update, state: dict, system: str, messages: list[dict],
                         *, closing: bool) -> str | None:
    """Call Claude; on failure roll back the user turn and tell the user. Returns text or None."""
    await _typing(update)
    try:
        return await coach.reply(system, messages, config.MODEL_DAILY)
    except Exception:
        log.exception("Claude API call failed")
        if not closing and state["turns"] and state["turns"][-1]["role"] == "user":
            state["turns"].pop()
            store.save_state(state)
        await update.effective_message.reply_text(
            "Hit a hiccup reaching my brain just now — resend that?"
        )
        return None


async def _run_evening_turn(update: Update, state: dict, messages: list[dict], *, closing: bool) -> None:
    system = ((config.PROMPT_DIR / "evening.md").read_text(encoding="utf-8")
              + "\n\n" + _render_evening_review(state.get("context")))
    workouts_block = _render_evening_workouts(state.get("context"))
    if workouts_block:
        system += "\n\n" + workouts_block
    reset_block = _render_reset(state.get("context"))
    if reset_block:
        system += "\n\n" + reset_block  # in reset mode, skip cadence nudges (don't pile on)
    else:
        cadence_block = _render_cadence_nudges(state.get("context"))
        if cadence_block:
            system += "\n\n" + cadence_block
    notes_block = _render_notes(state.get("context"))
    if notes_block:
        system += "\n\n" + notes_block
    assistant_text = await _api_or_hiccup(update, state, system, messages, closing=closing)
    if assistant_text is None:
        return
    display, block = coach.extract_block(assistant_text)
    if block is not None:
        try:
            clean = coach.validate_evening_block(block)
        except ValueError:
            log.warning("End-block present but invalid; keeping the check-in open")
            if not closing:
                state["turns"].append({"role": "assistant", "content": assistant_text})
                store.save_state(state)
            await update.effective_message.reply_text(
                (display or "Let's tidy that up.")
                + "\n\n(I couldn't log that cleanly — let's confirm tomorrow's plan, then /done.)"
            )
            return
        await _finalize_evening(update, state, display, clean)
        return
    if closing:
        await update.effective_message.reply_text(
            (display or assistant_text)
            + "\n\n(Not enough to log yet — give me today's energy 1–10 and tomorrow's top thing, then /done.)"
        )
        return
    state["turns"].append({"role": "assistant", "content": assistant_text})
    store.save_state(state)
    await update.effective_message.reply_text(display or assistant_text)


async def _run_morning_turn(update: Update, state: dict, messages: list[dict], *, closing: bool) -> None:
    system = ((config.PROMPT_DIR / "morning.md").read_text(encoding="utf-8")
              + "\n\n" + _render_morning_context(state.get("context")))
    reset_block = _render_reset(state.get("context"))
    if reset_block:
        system += "\n\n" + reset_block
    sleep_debt_block = _render_sleep_debt(state.get("context"))
    if sleep_debt_block:
        system += "\n\n" + sleep_debt_block
    assistant_text = await _api_or_hiccup(update, state, system, messages, closing=closing)
    if assistant_text is None:
        return
    display, block = coach.extract_block(assistant_text, "coach-morning")
    if block is not None:
        try:
            clean = coach.validate_morning_block(block)
        except ValueError:
            log.warning("Morning block present but invalid; keeping the check-in open")
            if not closing:
                state["turns"].append({"role": "assistant", "content": assistant_text})
                store.save_state(state)
            await update.effective_message.reply_text(
                (display or "Let's lock the first move.")
                + "\n\n(Couldn't log that cleanly — name the first physical action, then /done.)"
            )
            return
        await _finalize_morning(update, state, display, clean)
        return
    if closing:
        await update.effective_message.reply_text(
            (display or assistant_text)
            + "\n\n(Not launched yet — give me the first physical action + that the alarm/music are set, then /done.)"
        )
        return
    state["turns"].append({"role": "assistant", "content": assistant_text})
    store.save_state(state)
    await update.effective_message.reply_text(display or assistant_text)


async def _finalize_evening(update: Update, state: dict, display: str, clean: dict) -> None:
    state["turns"].append({"role": "assistant", "content": display})
    opened_at = datetime.fromisoformat(state["opened_at"])
    review_plan = (state.get("context") or {}).get("review_plan")
    if review_plan and clean.get("yesterday_done"):
        store.flip_commitments(review_plan["set_on"], clean["yesterday_done"],
                               review_plan.get("commitments", []))
    opener = state.get("opener") or config.EVENING_OPENER
    display_turns = [{"role": "assistant", "content": opener}] + state["turns"]
    store.append_evening(state["logical_day"], opened_at, clean, display_turns)
    resolved = store.resolve_notes(clean.get("notes_resolved") or [])
    _set_commitment_reminders(clean["commitments"], state["logical_day"])
    active_plan = {"set_on": state["logical_day"], "commitments": clean["commitments"]}
    store.save_state(store.reset_state(state, "evening", store.now(), active_plan=active_plan))
    log.info("Evening check-in logged for %s (%d note(s) resolved)", state["logical_day"], resolved)
    await update.effective_message.reply_text((display + "\n\n✅ Logged.").strip())


async def _finalize_morning(update: Update, state: dict, display: str, clean: dict) -> None:
    state["turns"].append({"role": "assistant", "content": display})
    opened_at = datetime.fromisoformat(state["opened_at"])
    oura = (state.get("context") or {}).get("sleep")
    opener = state.get("opener")
    display_turns = ([{"role": "assistant", "content": opener}] if opener else []) + state["turns"]
    store.append_morning(state["logical_day"], opened_at, clean, oura, display_turns)
    store.save_state(store.reset_state(state, "morning", store.now()))
    log.info("Morning check-in logged for %s", state["logical_day"])
    await update.effective_message.reply_text((display + "\n\n🚀 Launched.").strip())


# --- Scheduled jobs --------------------------------------------------------
def _reconcile_stale(now: datetime, today: str) -> None:
    """If a check-in from an EARLIER logical day is still open (the process was
    down when its closer should have run), record it (evening → missed; morning →
    just drop) and clear it before opening a new one."""
    prev = store.load_state()
    mode, day = prev.get("mode"), prev.get("logical_day")
    if mode and day and day != today:
        if mode == "evening":
            store.append_missed(day, now, "evening")
        log.info("Reconciled stale %s from %s", mode, day)
        store.save_state(store.reset_state(prev))


def _completed_today(state: dict, mode: str, today: str) -> bool:
    iso = state.get("last_completed", {}).get(mode)
    if not iso:
        return False
    try:
        return store.logical_day(datetime.fromisoformat(iso)).isoformat() == today
    except ValueError:
        return False


async def evening_ping_job(context: ContextTypes.DEFAULT_TYPE) -> None:
    """23:00 — open the evening check-in and send the opener, then exit."""
    if config.CHAT_ID is None:
        log.warning("evening_ping skipped: TELEGRAM_CHAT_ID not set")
        return
    if store.is_snoozed():
        log.info("evening_ping skipped: snoozed through %s", store.snooze_until())
        return
    now = store.now()
    today = store.logical_day(now).isoformat()
    _reconcile_stale(now, today)
    workouts, lapsed = await asyncio.to_thread(_evening_health, store.logical_day(now))
    state = _open_evening(now, workouts, lapsed)
    log.info("Evening ping fired for %s (%d workout(s), lapsed=%s)",
             today, len(workouts), [k["name"] for k in lapsed])
    await context.bot.send_message(chat_id=config.CHAT_ID, text=state["opener"])


async def evening_backstop_job(context: ContextTypes.DEFAULT_TYPE) -> None:
    """02:00 — one gentle nudge if the evening check-in is still open."""
    if config.CHAT_ID is None or store.is_snoozed():
        return
    state = store.load_state()
    if state.get("mode") == "evening":
        log.info("Evening backstop nudge for %s", state.get("logical_day"))
        await context.bot.send_message(
            chat_id=config.CHAT_ID,
            text="Your evening check-in's still open. Even a short one closes the loop — "
                 "just reply, or /evening to restart.",
        )


async def evening_miss_job(context: ContextTypes.DEFAULT_TYPE) -> None:
    """02:45 — if still not done, record the miss as data and clear the flag.

    Suppressed while snoozed: a rest/sick day must NOT be logged as a miss, or it would feed reset
    mode and break streaks. The check-in simply stays unrecorded (a neutral 'none' day)."""
    if config.CHAT_ID is None or store.is_snoozed():
        if store.is_snoozed():
            # still clear a dangling open-evening flag so state doesn't get stuck across the rest
            state = store.load_state()
            if state.get("mode") == "evening":
                store.save_state(store.reset_state(state))
        return
    state = store.load_state()
    if state.get("mode") == "evening":
        now = store.now()
        day = state.get("logical_day") or store.logical_day(now).isoformat()
        store.append_missed(day, now, "evening")
        store.save_state(store.reset_state(state))
        log.info("Evening check-in recorded as missed for %s", day)


TELEGRAM_LIMIT = 4000  # a little under Telegram's 4096 hard cap, for safety


async def _send_chunks(bot, chat_id: int, text: str) -> None:
    """Send a long message in <=TELEGRAM_LIMIT pieces, splitting on a line break."""
    while text:
        if len(text) <= TELEGRAM_LIMIT:
            await bot.send_message(chat_id=chat_id, text=text)
            return
        cut = text.rfind("\n", 0, TELEGRAM_LIMIT)
        if cut <= 0:
            cut = TELEGRAM_LIMIT
        await bot.send_message(chat_id=chat_id, text=text[:cut].rstrip())
        text = text[cut:].lstrip()


async def _post_weekly(bot, chat_id: int) -> None:
    """Generate and post the weekly review. One-way: no state machine, no transcript."""
    today = store.logical_day(store.now())
    week = store.read_recent_days(7, today)
    if not week.strip():
        await bot.send_message(chat_id=chat_id,
                               text="No log entries in the last 7 days — nothing to review yet.")
        return
    summary = store.summarize_week(week)
    # Extend the exact-numbers anchor with honest streaks (§28) and any snoozed rest days (§30).
    if config.STREAK_LOOKBACK_DAYS > 0:
        st = store.streaks(today, config.STREAK_LOOKBACK_DAYS)
        summary += (f"; non-negotiable streak: {st['current']} day(s) current, "
                    f"{st['longest']} longest in {config.STREAK_LOOKBACK_DAYS}d")
    rest = store.snoozed_days_in([today - timedelta(days=i) for i in range(7)])
    if rest:
        summary += f"; {rest} snoozed rest day(s) this week (legitimately off — not misses)"
    # Fetch enough workout history to cover both the 7-day training view and the calendar window.
    span = max(7, config.WEEKLY_CALENDAR_DAYS)
    all_workouts = await asyncio.to_thread(healthfit.workouts_in_range,
                                           today - timedelta(days=span - 1), today)
    wk_cutoff = (today - timedelta(days=6)).isoformat()
    week_workouts = [w for w in all_workouts if w["date"] >= wk_cutoff]
    workouts_block = ("\n\n# Workouts this week (HealthFit — objective)\n"
                      + healthfit.describe(week_workouts) if week_workouts else "")
    # Week-over-week memory (§29): feed last week's review so the reviewer can track patterns over time.
    prior = store.last_weekly_review(today)
    prior_block = ("\n\n# Last week's review (yours — for continuity ONLY: name what recurred, credit "
                   f"what improved, escalate a pattern you already flagged; do not just repeat it)\n{prior}"
                   if prior else "")
    system = (config.PROMPT_DIR / "weekly.md").read_text(encoding="utf-8")
    user = (
        "Here is the past week of the log — the source of truth. Checkboxes are committed-vs-actual; "
        "energy and sleep are logged per check-in. Give the user their weekly review.\n\n"
        f"# Computed summary (anchor — these numbers are exact)\n{summary}\n\n"
        f"# The week's log\n{week}{workouts_block}{prior_block}"
    )
    try:
        text = await coach.reply(system, [{"role": "user", "content": user}],
                                 config.MODEL_WEEKLY, max_tokens=config.MAX_TOKENS_WEEKLY)
    except Exception:
        log.exception("Weekly review API call failed")
        await bot.send_message(chat_id=chat_id,
                               text="Couldn't put the weekly review together just now — try /weekly again later.")
        return
    await _send_chunks(bot, chat_id, text)
    store.save_weekly_review(today, text)  # archive for next week's memory
    if config.WEEKLY_CALENDAR_DAYS > 0:
        await _post_calendar(bot, chat_id, today, all_workouts)
    log.info("Weekly review posted (week ending %s)", today.isoformat())


async def _post_calendar(bot, chat_id: int, today, workouts: list) -> None:
    """Append the consistency calendar as a monospace <pre> message (deterministic — not LLM-drawn)."""
    days = config.WEEKLY_CALENDAR_DAYS
    extra = []
    if healthfit.enabled():
        extra = [
            ("strength", {w["date"] for w in workouts if "strength" in (w.get("type") or "").lower()}),
            ("cycling", {w["date"] for w in workouts if "cycl" in (w.get("type") or "").lower()}),
        ]
    cal = store.consistency_calendar(today, days, extra_rows=extra)
    msg = f"📊 Consistency — last {days} days  (✓ done · gap ✗ missed)\n<pre>\n{cal}\n</pre>"
    try:
        await bot.send_message(chat_id=chat_id, text=msg, parse_mode=ParseMode.HTML)
    except Exception:
        log.warning("Calendar post failed", exc_info=True)


async def _post_accountability(bot, chat_id: int, who: str) -> None:
    """Draft an honest, first-person status message from the log for the user to copy-paste and send to
    a real person (§31). One-way generation (like the weekly): no state machine, no transcript. Grounded
    in the same computed anchor the weekly uses, so the draft can't quietly inflate the week."""
    today = store.logical_day(store.now())
    window = store.read_recent_days(config.ACCOUNTABILITY_DAYS, today)
    if not window.strip():
        await bot.send_message(
            chat_id=chat_id,
            text="No log entries in the last "
                 f"{config.ACCOUNTABILITY_DAYS} days — nothing honest to report yet.")
        return
    summary = store.summarize_week(window)
    recipient = (f"# Recipient / context the user gave\n{who}\n\n" if who else "")
    system = (config.PROMPT_DIR / "accountability.md").read_text(encoding="utf-8")
    user = (
        "Draft the user's accountability message from the log below — first person, honest, ready to send.\n\n"
        f"{recipient}"
        f"# Computed summary (anchor — these numbers are exact, do not inflate them)\n{summary}\n\n"
        f"# The recent log\n{window}"
    )
    try:
        text = await coach.reply(system, [{"role": "user", "content": user}],
                                 config.MODEL_WEEKLY, max_tokens=config.MAX_TOKENS_ACCOUNTABILITY)
    except Exception:
        log.exception("Accountability draft API call failed")
        await bot.send_message(
            chat_id=chat_id,
            text="Couldn't draft the status just now — try /accountability again later.")
        return
    # Send the draft on its own so it's a clean copy-paste; a short framing line precedes it.
    await bot.send_message(
        chat_id=chat_id,
        text="Here's a draft — edit it to sound like you, then send it to a real person. "
             "That's where the teeth are; I'm not the consequence.")
    await _send_chunks(bot, chat_id, text)
    log.info("Accountability draft posted (window ending %s)", today.isoformat())


async def weekly_review_job(context: ContextTypes.DEFAULT_TYPE) -> None:
    """Sunday evening (just before the evening ping) — post the blunt weekly review."""
    if config.CHAT_ID is None:
        log.warning("weekly_review skipped: TELEGRAM_CHAT_ID not set")
        return
    if store.is_snoozed():
        log.info("weekly_review skipped: snoozed through %s", store.snooze_until())
        return
    await _post_weekly(context.bot, config.CHAT_ID)


async def morning_backstop_job(context: ContextTypes.DEFAULT_TYPE) -> None:
    """13:00 — one gentle nudge if no morning check-in yet (deliberately light;
    a late start is legitimate, so no fixed-time 'missed' log)."""
    if config.CHAT_ID is None or store.is_snoozed():
        return
    state = store.load_state()
    today = store.logical_day(store.now()).isoformat()
    if state.get("mode") == "morning" or _completed_today(state, "morning", today):
        return
    log.info("Morning backstop nudge for %s", today)
    await context.bot.send_message(
        chat_id=config.CHAT_ID,
        text="Morning — ready when you are. /morning to set today's first move.",
    )


# --- Timed-slot reminders (§26 delivered via the §27 sweep) ----------------
async def reminder_sweep_job(context: ContextTypes.DEFAULT_TYPE) -> None:
    """Periodic sweep — the robust replacement for the old far-future one-shot timer.

    Each tick: fire every persisted reminder that has come due and is still before its slot, then drop
    it; discard stale (past-slot) ones silently. Because the persisted file is the single source of
    truth and the next tick is only seconds away, a misfire, a restart, or a brief sleep can no longer
    lose a reminder — the original far-future one-shot failure mode (§27). While snoozed, the bot stays quiet:
    due reminders are dropped without pinging."""
    if config.CHAT_ID is None:
        return
    parts = store.due_reminders(store.now(), config.REMINDER_LEAD_MINUTES)
    snoozed = store.is_snoozed()
    for r in parts["fire"]:
        if not snoozed:
            try:
                await context.bot.send_message(chat_id=config.CHAT_ID, text="⏰ " + r["text"])
            except Exception:
                log.warning("Reminder send failed for %s", r.get("id"), exc_info=True)
                continue  # leave it pending; a later sweep retries (still within the lead window)
        store.remove_reminder(r["id"])
    for r in parts["drop"]:
        store.remove_reminder(r["id"])


def _set_commitment_reminders(commitments: list, set_on_iso: str) -> None:
    """At evening finalize: persist a reminder for each commitment that pinned a clock time. Delivery
    is the sweep's job (:func:`reminder_sweep_job`) — there is no in-memory timer to lose, so the
    persisted file alone guarantees the ping."""
    lead = config.REMINDER_LEAD_MINUTES
    if lead <= 0:
        return
    now = store.now()
    for c in commitments:
        at = c.get("at")
        if not at:
            continue
        fire_at = store.commitment_fire_at(set_on_iso, at, lead)
        if fire_at is None or fire_at <= now:
            continue
        cue = (c.get("when") or "").strip()
        text = f"{lead} min to your {at} slot: {c['text'].strip()}" + (f" — {cue}" if cue else "")
        store.add_reminder(fire_at.isoformat(), text)


# --- Scheduling + entry point ---------------------------------------------
def _parse_hhmm(s: str) -> dtime:
    """'HH:MM' -> a timezone-aware datetime.time in the configured zone."""
    h, m = s.split(":")
    return dtime(int(h), int(m), tzinfo=config.tz())


def _schedule(app: Application) -> None:
    jq = app.job_queue
    jq.run_daily(evening_ping_job, _parse_hhmm(config.EVENING_PING), name="evening_ping")
    jq.run_daily(evening_backstop_job, _parse_hhmm(config.EVENING_BACKSTOP), name="evening_backstop")
    jq.run_daily(evening_miss_job, _parse_hhmm(config.EVENING_MISS), name="evening_miss")
    jq.run_daily(morning_backstop_job, _parse_hhmm(config.MORNING_BACKSTOP), name="morning_backstop")
    # Weekly reviewer: Sunday (PTB day 0) just before the evening ping. days=(0,) restricts the
    # otherwise-daily job to Sundays.
    jq.run_daily(weekly_review_job, _parse_hhmm(config.WEEKLY_REVIEW),
                 days=(config.WEEKLY_REVIEW_DAY,), name="weekly_review")
    # Timed-slot reminders are delivered by a frequent sweep of the persisted file (§27), not a
    # one-shot timer — so a misfire/restart/brief-sleep can't drop a reminder. First tick after one
    # interval; that's fine since reminders are minutes out, never seconds.
    if config.REMINDER_LEAD_MINUTES > 0 and config.REMINDER_SWEEP_SECONDS > 0:
        jq.run_repeating(reminder_sweep_job, interval=config.REMINDER_SWEEP_SECONDS,
                         first=config.REMINDER_SWEEP_SECONDS, name="reminder_sweep")


def main() -> None:
    config.validate()
    if config.CHAT_ID is None:
        log.warning("TELEGRAM_CHAT_ID not set — scheduled pings are disabled until you set it "
                    "(message the bot once to get your id, paste it into .env, restart).")
    app = Application.builder().token(config.TELEGRAM_TOKEN).build()
    app.add_handler(CommandHandler("start", start_cmd))
    app.add_handler(CommandHandler("evening", evening_cmd))
    app.add_handler(CommandHandler("morning", morning_cmd))
    app.add_handler(CommandHandler("weekly", weekly_cmd))
    app.add_handler(CommandHandler("accountability", accountability_cmd))
    app.add_handler(CommandHandler("note", note_cmd))
    app.add_handler(CommandHandler("notes", notes_cmd))
    app.add_handler(CommandHandler("snooze", snooze_cmd))
    app.add_handler(CommandHandler("done", done_cmd))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, on_message))
    _schedule(app)
    log.info("coach-bot starting. Evening %s/%s/%s, morning backstop %s, weekly Sun %s (%s). "
             "Oura %s, HealthFit %s. Long-polling…",
             config.EVENING_PING, config.EVENING_BACKSTOP, config.EVENING_MISS,
             config.MORNING_BACKSTOP, config.WEEKLY_REVIEW, config.TIMEZONE_NAME,
             "on" if health.enabled() else "off",
             "on" if healthfit.enabled() else "off")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
