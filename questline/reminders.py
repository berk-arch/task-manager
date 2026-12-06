"""Which reminders are due right now. Pure Python (no Qt), so it is easy to test.

Three kinds, each with a key that is stored once shown (Store.reminded), so nothing is
shown twice, not even after a restart or an undo:
  - "at"      a time you set on the quest (remind_at). Always shown, also outside working
              hours, and still shown at start-up if it passed while Questline was closed.
  - "morning" on the day a quest is due (from the "morning" time on, and while still due).
  - "before"  some minutes before a quest's due time (until that time has passed).
plus a daily "summary" of overdue quests. The automatic ones wait for working hours.
Done quests never remind.
"""
import collections
import datetime

from .store import parse_date, parse_time, parse_stamp

Reminder = collections.namedtuple("Reminder", "key qid kind when text")

BEFORE_CHOICES = [(0, "Off"), (15, "15 minutes"), (30, "30 minutes"), (60, "1 hour"),
                  (120, "2 hours"), (240, "4 hours")]


def _t(s, default):
    return parse_time(s) or parse_time(default)


def in_work_time(now, cfg):
    """Inside working hours (and on a working day)? Automatic reminders wait for this."""
    if now.weekday() >= 5 and not cfg.get("work_weekends"):
        return False
    start, end = _t(cfg.get("work_start"), "08:00"), _t(cfg.get("work_end"), "18:00")
    return start <= now.time() < end


def due_datetime(q):
    """The deadline as a datetime (end of day when it has no time), or None."""
    d = parse_date(q["due"])
    if d is None:
        return None
    t = parse_time(q["due_time"]) or datetime.time(23, 59)
    return datetime.datetime.combine(d, t)


def _minutes(n):
    if n % 60 == 0:
        return "%d hour%s" % (n // 60, "" if n == 60 else "s")
    return "%d minutes" % n


def pending(store, now, cfg):
    """(to_show, also_done): the reminders to show now (not shown before), oldest first, and
    keys to record without showing them (a "morning" one when "before" is shown too)."""
    if not cfg.get("reminders_on", True):
        return [], []
    out = []
    work = in_work_time(now, cfg)
    morning = _t(cfg.get("morning_time"), "09:00")
    before = int(cfg.get("remind_before_min", 60) or 0)
    for qid, q in store.quests.items():
        if q["done"] or q.get("cancelled"):
            continue
        at = parse_stamp(q["remind_at"])
        if at is not None and at <= now:
            out.append(Reminder("at:%s:%s" % (qid, q["remind_at"]), qid, "at", at,
                                "Reminder you set for %s" % at.strftime("%H:%M")))
        due = due_datetime(q)
        if due is None or not work or due <= now:
            continue                    # overdue ones are in the daily summary instead
        d = due.date()
        if cfg.get("remind_due_morning", True) and d == now.date() and now.time() >= morning:
            text = "Due today" + (" at " + q["due_time"] if q["due_time"] else "")
            out.append(Reminder("morning:%s:%s" % (qid, q["due"]), qid, "morning",
                                datetime.datetime.combine(d, morning), text))
        if before and q["due_time"] and due - datetime.timedelta(minutes=before) <= now:
            left = max(1, int((due - now).total_seconds() // 60))
            out.append(Reminder("before:%s:%sT%s" % (qid, q["due"], q["due_time"]), qid, "before",
                                due - datetime.timedelta(minutes=before),
                                "Due at %s (in %s)" % (q["due_time"], _minutes(left))))
    out = [r for r in out if r.key not in store.reminded]
    # one quest due soon can match "morning" and "before" at once: show only the closer one
    seen, unique = set(), []
    for r in sorted(out, key=lambda r: (r.qid, {"before": 0, "at": 1, "morning": 2}[r.kind])):
        if r.kind == "morning" and r.qid in seen:
            continue
        seen.add(r.qid)
        unique.append(r)
    extra = [r for r in out if r not in unique]          # still marked as shown, not shown
    unique.sort(key=lambda r: r.when)
    return unique, [r.key for r in extra]


def summary(store, now, cfg):
    """(key, [overdue quest ids]) when today's overdue summary is due, else None.
    Its key is recorded even when nothing is overdue, so it is checked once a day."""
    if not (cfg.get("reminders_on", True) and cfg.get("summary_on", True)):
        return None
    key = "summary:%s" % now.date().isoformat()
    if key in store.reminded or not in_work_time(now, cfg):
        return None
    if now.time() < _t(cfg.get("summary_time"), "09:00"):
        return None
    late = [qid for qid, q in store.quests.items() if store.due_state(qid, now) == "overdue"]
    return key, late


def snooze_choices(now, cfg):
    """(label, datetime) for the Snooze menu."""
    morning = _t(cfg.get("morning_time"), "09:00")
    nxt = now.date() + datetime.timedelta(days=1)
    while nxt.weekday() >= 5 and not cfg.get("work_weekends"):
        nxt += datetime.timedelta(days=1)
    label = "Tomorrow" if nxt == now.date() + datetime.timedelta(days=1) else "Monday"
    now = now.replace(second=0, microsecond=0)
    return [("10 minutes", now + datetime.timedelta(minutes=10)),
            ("1 hour", now + datetime.timedelta(hours=1)),
            ("%s %s" % (label, morning.strftime("%H:%M")), datetime.datetime.combine(nxt, morning))]


def remind_choices(now, cfg):
    """(label, datetime) for "Remind me..." on a quest."""
    out = [("In 10 minutes", now.replace(second=0, microsecond=0) + datetime.timedelta(minutes=10)),
           ("In 1 hour", now.replace(second=0, microsecond=0) + datetime.timedelta(hours=1))]
    for hhmm in ("14:00", "16:00"):
        t = parse_time(hhmm)
        if now.time() < t:
            out.append(("Today %s" % hhmm, datetime.datetime.combine(now.date(), t)))
            break
    return out + snooze_choices(now, cfg)[2:]
