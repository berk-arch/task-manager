"""Daily focus (Phase 11): when the morning window opens, and its greetings.

Pure Python (no Qt), so the time rules are easy to test with a fake clock."""
import random
import datetime

WELCOME = [
    "Good morning! Nice to see you.",
    "Morning! Let's make today a good one.",
    "Hello again. One step at a time today.",
    "Good morning. Coffee first, then quests.",
    "Welcome back! Your quests missed you.",
    "Morning! Small steps still move you forward.",
    "Good to see you. Let's pick today's focus.",
    "Hello! A fresh day, a fresh start.",
    "Good morning. You've got this.",
    "Morning! Pick a few, finish a few.",
    "Welcome in. Let's keep it simple today.",
    "Good morning! Ready when you are.",
    "Hi there. What matters most today?",
    "Morning! Yesterday is done, today is new.",
    "Good morning. Take a breath and begin.",
    "Welcome back. Steady wins the day.",
    "Morning! Let's clear a few quests.",
    "Hello! Glad you're here.",
    "Good morning. Keep it light, keep it moving.",
    "Morning! One good choice at a time.",
    # Arabic (v0.14.1; cut to 2 in v0.14.2) and the same greeting in Latin letters
    "السلام عليكم",
    "صباح الخير",
    "As-salāmu ʿalaykum",
]

WEEKEND = [
    "Working on a weekend? Respect. When did you get in?",
    "Weekend shift! Hope it's a short one. What time did you arrive?",
    "Quests don't sleep, but you should. When did you start?",
    "A weekend visit! Don't forget to rest later. Arrival time?",
    "The office is quiet today. When did you get here?",
    "Weekend mode: on. What time did you come in?",
    "Bonus day! When did you arrive?",
    "Hope there's good coffee today. When did you get in?",
    "Weekend hero spotted. What time did you start?",
    "Let's keep it short so you can enjoy the weekend. Arrival time?",
]


def is_weekend(day):
    return day.weekday() >= 5


def _t(s, fallback):
    try:
        return datetime.datetime.strptime(s, "%H:%M").time()
    except (TypeError, ValueError):
        return fallback


def morning_due(now, cfg, daily):
    """Should the morning window open by itself now? Between the ask time (08:30) and the
    'ask until' time (10:00), once a day: so it opens at 08:30 if Questline is running, or
    right after start if it is started later but before 10:00."""
    if not cfg.get("focus_on", True):
        return False
    if daily.get("morning_asked") == now.date().isoformat():
        return False
    start = _t(cfg.get("focus_ask_time"), datetime.time(8, 30))
    until = _t(cfg.get("focus_ask_until"), datetime.time(10, 0))
    return start <= now.time() < until


def greeting(daily, today, rng=random):
    """The day's message: (text, kind, index). Stays the same all day; a new day never repeats
    the previous day's message (from the same pool). Updates `daily` in place."""
    kind = "weekend" if is_weekend(today) else "weekday"
    pool = WEEKEND if kind == "weekend" else WELCOME
    day = today.isoformat()
    idx = daily.get("msg_idx", -1)
    if daily.get("msg_day") == day and daily.get("msg_kind") == kind and 0 <= idx < len(pool):
        return pool[idx], kind, idx
    last = idx if daily.get("msg_kind") == kind else -1
    choices = [i for i in range(len(pool)) if i != last]
    idx = rng.choice(choices)
    daily.update(msg_day=day, msg_kind=kind, msg_idx=idx)
    return pool[idx], kind, idx


def round5(t):
    """datetime.time -> 'HH:MM' rounded to the nearest 5 minutes (never past 23:55)."""
    m = min(int(round((t.hour * 60 + t.minute) / 5.0)) * 5, 23 * 60 + 55)
    return "%02d:%02d" % divmod(m, 60)
