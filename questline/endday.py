"""End of day (Phase 12): when the finish window opens, overtime, and the day log book.

Pure Python (no Qt), so the time rules and the log are easy to test with a fake clock.

What was asked and answered today lives in `store.daily` (never part of undo):
  end_day       the date the keys below belong to
  end_next      "HH:MM": ask (again) at this time;  "" = no more asks that day
  end_answered  True once Save (or an overtime button) was pressed that day
  end_mood, end_note, end_overtime   the answer so far
"""
import os
import re
import datetime

from .config import LOG_FILE

MOODS = [("relaxing", "😴", "Relaxing"),
         ("chill", "☕", "Chill"),
         ("medium", "🙂", "Medium"),
         ("high", "🔥", "High productive")]
MOOD_KEYS = [m[0] for m in MOODS]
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


def ask_time_for(cfg, overtime):
    for leave, ask in overtime_options(cfg):
        if leave == overtime:
            return ask
    return ""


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
                     end_mood="", end_note="", end_overtime="")


def snooze(daily, day, now, minutes=LATER_MIN):
    """Later (or the window was closed): ask again in 30 minutes. Past midnight: not again
    (the day is then logged as it stands)."""
    _today(daily, day)
    later = now + datetime.timedelta(minutes=minutes)
    daily["end_next"] = hhmm(later.time()) if later.date() == day else ""


def answer(daily, cfg, day, now, mood, note, overtime):
    """Save (or an overtime button): keep the answer; with overtime, ask again at its time
    (18:45 for 19:30) unless that time has already passed."""
    _today(daily, day)
    daily.update(end_answered=True, end_mood=mood if mood in MOOD_KEYS else "",
                 end_note=" ".join((note or "").split()), end_overtime=overtime or "")
    ask = ask_time_for(cfg, overtime) if overtime else ""
    later_today = ask and now.date() == day and now.time() < _t(ask, datetime.time(23, 59))
    daily["end_next"] = ask if later_today else ""


# ---- the log book
def log_path(data_file):
    return os.path.join(os.path.dirname(os.path.abspath(data_file)), LOG_FILE)


def mood_text(mood):
    for key, emoji, label in MOODS:
        if key == mood:
            return "%s %s" % (emoji, label)
    return ""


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


def build_entry(day, quests, focus_ids, arrived="", answered=False, mood="", note="",
                overtime=""):
    """The day's log entry as text (no trailing newline)."""
    closed = closed_on(quests, day)
    focus = [q for q in focus_ids if q in quests]
    done = sum(1 for q in focus if q in closed)
    if not answered:
        how = "(no answer)"
    else:
        how = mood_text(mood) or "(mood not given)"
    goal = "Focus: %d of %d done" % (done, len(focus)) if focus else "Focus: none picked"
    lines = ["%s (%s)   %s   %s" % (day.isoformat(), DAY_ABBR[day.weekday()], how, goal)]
    extra = []
    if arrived:
        extra.append("Arrived %s" % arrived)
    if overtime:
        extra.append("Overtime: until %s" % overtime)
    if extra:
        lines.append("  " + "   ".join(extra))
    if note:
        lines.append("  Note: " + note)
    if closed:
        lines.append("  Closed today:")
        fset = set(focus)
        for qid in closed:
            title = " ".join(str(quests[qid].get("title", "")).split())
            lines.append("    %s %s" % ("[focus]" if qid in fset else "       ", title))
    else:
        lines.append("  Closed today: nothing")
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
