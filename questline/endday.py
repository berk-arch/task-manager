"""End of day (Phase 12): when the finish window opens, overtime, and the day log book.

Pure Python (no Qt), so the time rules and the log are easy to test with a fake clock.

What was asked and answered today lives in `store.daily` (never part of undo):
  end_day       the date the keys below belong to
  end_next      "HH:MM": ask (again) at this time;  "" = no more asks that day
  end_answered  True once Save (or an overtime button) was pressed that day
  end_mood, end_feel, end_note, end_overtime   the answer so far
  end_msg_day, end_msg_idx   the day's farewell line
"""
import os
import re
import random
import datetime

from . import daycount
from .config import LOG_FILE

# Productivity of the day, 5 steps (v0.14.1). Pick one.
MOODS = [("very_slow", "😴", "Very slow"),
         ("light", "☕", "Light"),
         ("steady", "🙂", "Steady"),
         ("productive", "💪", "Productive"),
         ("very_productive", "🔥", "Very productive")]
# The four answers of v0.14, so days answered with them are still logged correctly.
OLD_MOODS = [("relaxing", "😴", "Relaxing"),
             ("chill", "☕", "Chill"),
             ("medium", "🙂", "Medium"),
             ("high", "🔥", "High productive")]
MOOD_KEYS = [m[0] for m in MOODS] + [m[0] for m in OLD_MOODS]
# How you feel (optional). Worst to best, like productivity: Stressed left, Good right.
FEELINGS = [("stressed", "😤", "Stressed"),
            ("tired", "😩", "Tired"),
            ("okay", "😐", "Okay"),
            ("good", "😊", "Good")]
FEEL_KEYS = [f[0] for f in FEELINGS]

# The line under "How was your day?": 10 English, 5 Arabic.
FAREWELL = [
    "Well done today.",
    "See you tomorrow!",
    "The quests will wait. Go rest.",
    "Another day done. Nice work.",
    "Time to switch off.",
    "Good work. Safe trip home.",
    "Every step counts, even the small ones.",
    "Rest well, start fresh.",
    "That's a wrap for today.",
    "Thanks for showing up today.",
    "يعطيك العافية",
    "مع السلامة",
    "إلى اللقاء",
    "تصبح على خير",
    "في أمان الله",
]
LATER_MIN = 30                  # "Later" asks again after this many minutes
DAY_ABBR = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
ENTRY_START = re.compile(r"^\d{4}-\d{2}-\d{2} ")   # a log entry starts with its date


def _t(s, fallback):
    try:
        return datetime.datetime.strptime(s, "%H:%M").time()
    except (TypeError, ValueError):
        return fallback


def hhmm(t):
    return "%02d:%02d" % (t.hour, t.minute)


def overtime_options(cfg):
    """[(leave 'HH:MM', ask 'HH:MM'), ...]: 'I'll leave at 19:30' asks again at 18:45."""
    return [(cfg.get("ot1_leave", "19:30"), cfg.get("ot1_ask", "18:45")),
            (cfg.get("ot2_leave", "21:00"), cfg.get("ot2_ask", "20:30"))]


CUSTOM_ASK_BEFORE = 45          # your own leave time ("Other time…"): ask again this many minutes before


def ask_time_for(cfg, overtime):
    """When the finish window comes back for this leave time: the set time for the two overtime
    buttons, otherwise 45 minutes before your own time ('' if that can't be read)."""
    for leave, ask in overtime_options(cfg):
        if leave == overtime:
            return ask
    try:
        t = datetime.datetime.strptime(overtime, "%H:%M")
    except (TypeError, ValueError):
        return ""
    ask = t - datetime.timedelta(minutes=CUSTOM_ASK_BEFORE)
    return hhmm(ask.time()) if ask.date() == t.date() else ""


def next_ask(cfg, daily, day):
    """When the finish window should open (again) on `day`: 'HH:MM', or '' for not again."""
    if daily.get("end_day") == day.isoformat():
        return daily.get("end_next", "")
    return cfg.get("end_ask_time", "16:00")


def end_due(now, cfg, daily):
    """Should the finish window open by itself now? From the ask time (16:00) until midnight,
    so a start later that evening still asks (the same-evening catch-up)."""
    if not cfg.get("end_on", True):
        return False
    nxt = next_ask(cfg, daily, now.date())
    return bool(nxt) and now.time() >= _t(nxt, datetime.time(16, 0))


def _today(daily, day):
    """Make `daily`'s end-of-day keys belong to `day` (clears an older day's answer)."""
    if daily.get("end_day") != day.isoformat():
        daily.update(end_day=day.isoformat(), end_next="", end_answered=False,
                     end_mood="", end_feel="", end_note="", end_overtime="")


def snooze(daily, cfg, day, now, minutes=LATER_MIN):
    """Later (or the window was closed): ask again in 30 minutes, but never earlier than it
    would have asked anyway. So closing a window opened early with 🌙 waits for 16:00 (or the
    overtime time), and closing it after the day was answered doesn't bring it back.
    Past midnight: not again (the day is then logged as it stands)."""
    pending = next_ask(cfg, daily, day)         # "" = it wasn't going to ask again today
    _today(daily, day)
    later = now + datetime.timedelta(minutes=minutes)
    if not pending or later.date() != day:
        daily["end_next"] = ""
    else:
        daily["end_next"] = max(hhmm(later.time()), pending)


def answer(daily, cfg, day, now, mood, note, overtime, feel=""):
    """Save (or an overtime button): keep the answer; with overtime, ask again at its time
    (18:45 for 19:30) unless that time has already passed."""
    _today(daily, day)
    daily.update(end_answered=True, end_mood=mood if mood in MOOD_KEYS else "",
                 end_feel=feel if feel in FEEL_KEYS else "",
                 end_note=" ".join((note or "").split()), end_overtime=overtime or "")
    ask = ask_time_for(cfg, overtime) if overtime else ""
    later_today = ask and now.date() == day and now.time() < _t(ask, datetime.time(23, 59))
    daily["end_next"] = ask if later_today else ""


# ---- the log book
def log_path(data_file):
    return os.path.join(os.path.dirname(os.path.abspath(data_file)), LOG_FILE)


def mood_text(mood):
    """'🙂 Steady (3 of 5)'; an answer from v0.14 reads '☕ Chill (2 of 4)'."""
    for scale in (MOODS, OLD_MOODS):
        for i, (key, emoji, label) in enumerate(scale):
            if key == mood:
                return "%s %s (%d of %d)" % (emoji, label, i + 1, len(scale))
    return ""


def feel_text(feel):
    for key, emoji, label in FEELINGS:
        if key == feel:
            return "%s %s" % (emoji, label)
    return ""


def is_arabic(text):
    return any(0x0600 <= ord(ch) <= 0x06FF for ch in text)


def farewell(daily, today, rng=random):
    """The finish window's line: the same all day, never the previous day's. Updates `daily`."""
    day, idx = today.isoformat(), daily.get("end_msg_idx", -1)
    if daily.get("end_msg_day") == day and 0 <= idx < len(FAREWELL):
        return FAREWELL[idx]
    idx = rng.choice([i for i in range(len(FAREWELL)) if i != idx])
    daily.update(end_msg_day=day, end_msg_idx=idx)
    return FAREWELL[idx]


def closed_on(quests, day):
    """Quests closed on `day`, oldest first (by their done_at time)."""
    out = []
    for qid, q in quests.items():
        if not q.get("done") or not q.get("done_at"):
            continue
        try:
            t = datetime.datetime.fromisoformat(q["done_at"])
        except ValueError:
            continue
        if t.date() == day:
            out.append((t, qid))
    out.sort()
    return [qid for _, qid in out]


def cancelled_on(quests, day):
    """Quests cancelled on `day`, oldest first (Phase 16)."""
    out = []
    for qid, q in quests.items():
        try:
            t = datetime.datetime.fromisoformat(q.get("cancelled") or "")
        except (TypeError, ValueError):
            continue
        if t.date() == day:
            out.append((t, q.get("kind") == "side", qid))       # a quest before its side quests
    out.sort()
    return [qid for _t, _side, qid in out]


def build_entry(day, quests, focus_ids, arrived="", answered=False, mood="", note="",
                overtime="", feel=""):
    """The day's log entry as text (no trailing newline)."""
    closed = closed_on(quests, day)
    focus = [q for q in focus_ids if q in quests]
    done = sum(1 for q in focus if q in closed)
    goal = "Focus: %d of %d done" % (done, len(focus)) if focus else "Focus: none picked"
    lines = ["%s (%s)   %s" % (day.isoformat(), DAY_ABBR[day.weekday()], goal)]
    if not answered:
        lines.append("  Productivity: (no answer)")
    else:
        how = "  Productivity: " + (mood_text(mood) or "(not given)")
        if feel_text(feel):
            how += "   Feeling: " + feel_text(feel)
        lines.append(how)
    extra = []
    if arrived:
        extra.append("Arrived %s" % arrived)
    if overtime:
        extra.append("Overtime: until %s" % overtime)
    if extra:
        lines.append("  " + "   ".join(extra))
    if note:
        lines.append("  Note: " + note)
    lines.append("  Numbers today: " + daycount.line(daycount.count(quests, day, day)))
    if closed:
        lines.append("  Closed today:")
        fset = set(focus)
        for qid in closed:
            title = " ".join(str(quests[qid].get("title", "")).split())
            lines.append("    %s %s" % ("[focus]" if qid in fset else "       ", title))
    else:
        lines.append("  Closed today: nothing")
    gone = cancelled_on(quests, day)
    if gone:
        lines.append("  Cancelled today:")
        for qid in gone:
            q = quests[qid]
            why = " ".join(str(q.get("cancel_note", "")).split())
            lines.append("            %s%s" % (" ".join(str(q.get("title", "")).split()),
                                              "  (%s)" % why if why else ""))
    return "\n".join(lines)


def entry_for(store, day):
    """The entry for `day` from the store: its answer (if `daily` holds that day's) and its
    focus list (if the store's focus list is that day's)."""
    d = store.daily
    mine = d.get("end_day") == day.isoformat()
    f = store.focus if store.focus.get("date") == day.isoformat() else {"ids": [], "arrived": ""}
    return build_entry(day, store.quests, f["ids"], f["arrived"],
                       answered=mine and bool(d.get("end_answered")),
                       mood=d.get("end_mood", "") if mine else "",
                       feel=d.get("end_feel", "") if mine else "",
                       note=d.get("end_note", "") if mine else "",
                       overtime=d.get("end_overtime", "") if mine else "")


def split_entries(text):
    """-> (text before the first entry, [entry text, ...]) with entries stripped."""
    head, entries, cur = [], [], None
    for line in text.splitlines():
        if ENTRY_START.match(line):
            if cur is not None:
                entries.append("\n".join(cur).rstrip())
            cur = [line]
        elif cur is None:
            head.append(line)
        else:
            cur.append(line)
    if cur is not None:
        entries.append("\n".join(cur).rstrip())
    return "\n".join(head).rstrip(), entries


def write_entry(path, day, entry):
    """Put `entry` in the log: replace that day's entry if there is one (so answering again
    never adds a second one), else add it at the bottom. Raises OSError if it can't be written.
    A log that isn't valid UTF-8 (edited by hand) is kept aside, never overwritten."""
    text = ""
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8-sig") as f:
                text = f.read()
        except UnicodeDecodeError:
            stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
            os.replace(path, path[:-4] + ".broken-" + stamp + ".txt")
            text = ""
    head, entries = split_entries(text)
    key = day.isoformat() + " "
    for i, e in enumerate(entries):
        if e.startswith(key):
            entries[i] = entry
            break
    else:
        entries.append(entry)
    body = "\n\n".join(([head] if head else []) + entries) + "\n"
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\r\n") as f:   # opens cleanly in Notepad
        f.write(body)
    os.replace(tmp, path)


def finish_day(store, cfg, path, today):
    """Before a new day starts (midnight, or the first start of a later day): write the old
    day's entry one last time, so it also lists quests closed after answering, or says
    "no answer". Returns the day written, or None."""
    if not cfg.get("end_on", True):
        return None
    try:
        day = datetime.date.fromisoformat(store.focus.get("date") or "")
    except ValueError:
        return None
    if day >= today:
        return None
    write_entry(path, day, entry_for(store, day))
    return day
