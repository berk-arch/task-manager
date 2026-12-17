"""The Progress page's extra tracks (v0.25.1): one chart under the three of v0.25, picked with
"Show:". No Qt. Only the chosen track is worked out, only while the page is open.

track(name, ...) returns what the chart draws:
  {"type": "bars",  "series": [(name, colour key, [value or None per slot])], "unit": "" / "%",
   "tips": [text per slot], "head": text}
  {"type": "hbars", "rows": [(label, value, colour key or "#hex")], "head": text}
  {"type": "line",  "values": [minutes or None per slot], "marks": [bool per slot],
   "lo": minutes, "hi": minutes, "tips": [...], "head": text}
  {"type": "big",   "items": [(big text, small text)], "head": text}
Colour keys: teal, blue, red, amber, side, muted."""
import datetime
import re
from collections import Counter

from .endday import split_entries
from .progress import period_end

TRACKS = [("focus", "Focus hits"), ("opened", "Opened vs closed"), ("ontime", "On time vs late"),
          ("chapter", "By chapter"), ("category", "By category"), ("streak", "Streak"),
          ("weekday", "Busiest weekday"), ("hours", "Working hours"), ("cancelled", "Cancelled")]
TRACK_KEYS = [k for k, _n in TRACKS]
WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
FOCUS_RE = re.compile(r"Focus: (\d+) of (\d+) done")
ARRIVED_RE = re.compile(r"Arrived (\d{1,2}):(\d{2})")
OVERTIME_RE = re.compile(r"Overtime: until (\d{1,2}:\d{2})")
NO_CATEGORY = "No category"


# ---- the day log, the rest of each entry (v0.25 reads productivity and feeling)
def parse_days(text):
    """date -> {"focus": (done, picked) or None, "arrived": minutes or None, "overtime": "19:30"
    or ""} for every entry in the day log."""
    out = {}
    for entry in split_entries(text)[1]:
        try:
            day = datetime.date.fromisoformat(entry[:10])
        except ValueError:
            continue
        m = FOCUS_RE.search(entry)
        a = ARRIVED_RE.search(entry)
        o = OVERTIME_RE.search(entry)
        out[day] = {"focus": (int(m.group(1)), int(m.group(2))) if m and int(m.group(2)) else None,
                    "arrived": int(a.group(1)) * 60 + int(a.group(2)) if a else None,
                    "overtime": o.group(1) if o else ""}
    return out


def today_from_store(store, today, days):
    """Today's focus and arrival come from the store (the log entry is written later, or is
    older than the last tick). Returns `days` with today's line replaced."""
    f = store.focus
    if f.get("date") != today.isoformat():
        return days
    picked = [q for q in f.get("ids", []) if q in store.quests]
    done = sum(1 for q in picked if _done_on(store.quests[q]) == today)
    line = dict(days.get(today, {"overtime": ""}))
    line["focus"] = (done, len(picked)) if picked else None
    line["arrived"] = _minutes(f.get("arrived", "")) if f.get("arrived") else line.get("arrived")
    d = store.daily
    if d.get("end_day") == today.isoformat() and d.get("end_overtime"):
        line["overtime"] = d["end_overtime"]
    out = dict(days)
    out[today] = line
    return out


# ---- small helpers
def _minutes(hhmm):
    try:
        h, m = hhmm.split(":")
        return int(h) * 60 + int(m)
    except (AttributeError, ValueError):
        return None


def _when(s):
    try:
        return datetime.datetime.fromisoformat(s or "")
    except (TypeError, ValueError):
        return None


def _done_on(q):
    t = _when(q.get("done_at")) if q.get("done") else None
    return t.date() if t else None


def _hhmm(minutes):
    return "%02d:%02d" % (minutes // 60, minutes % 60)


def slot_days(kind, start, today):
    """The days of one slot, up to today."""
    e = min(period_end(kind, start), today)
    return [start + datetime.timedelta(days=i) for i in range((e - start).days + 1)] if e >= start else []


def _per_slot(kind, starts, today, by_day):
    """Sum a Counter of date -> n over each slot (None for a slot after today)."""
    out = []
    for s in starts:
        days = slot_days(kind, s, today)
        out.append(sum(by_day.get(d, 0) for d in days) if days else None)
    return out


def _plural(n, word):
    return "%d %s%s" % (n, word, "" if n == 1 else "s")


# ---- the tracks
def track(name, kind, starts, today, store, days, tips):
    """`starts`: the slot starts of the page (as in progress.compute); `days`: parse_days();
    `tips`: the long date label per slot."""
    quests = store.quests
    first = starts[0]
    last = min(period_end(kind, starts[-1]), today)
    in_page = lambda d: d is not None and first <= d <= last     # noqa: E731

    if name == "focus":
        days = today_from_store(store, today, days)
        vals, tip = [], []
        for s, t in zip(starts, tips):
            hits = [days[d]["focus"] for d in slot_days(kind, s, today)
                    if d in days and days[d].get("focus")]
            done, picked = sum(h[0] for h in hits), sum(h[1] for h in hits)
            vals.append(round(100 * done / picked) if picked else None)
            tip.append("%s\n%s" % (t, "%d of %d focus quests done" % (done, picked) if picked
                                   else "No focus list"))
        done = [v for v in vals if v is not None]
        head = "Average: %d%%" % round(sum(done) / len(done)) if done else "No focus lists yet"
        return {"type": "bars", "series": [("Focus done", "teal", vals)], "unit": "%",
                "tips": tip, "head": head}

    if name in ("opened", "cancelled"):
        opened, gone = Counter(), Counter()
        for q in quests.values():
            t = _when(q.get("created"))
            if t:
                opened[t.date()] += 1
            t = _when(q.get("cancelled"))
            if t:
                gone[t.date()] += 1
        if name == "cancelled":
            vals = _per_slot(kind, starts, today, gone)
            tip = ["%s\n%s cancelled" % (t, _plural(v or 0, "quest")) for t, v in zip(tips, vals)]
            return {"type": "bars", "series": [("Cancelled", "red", vals)], "unit": "", "tips": tip,
                    "head": "Total: %d" % sum(v or 0 for v in vals)}
        closed = Counter(d for d in (_done_on(q) for q in quests.values()) if d)
        o, c = _per_slot(kind, starts, today, opened), _per_slot(kind, starts, today, closed)
        tip = ["%s\n%d opened, %d closed" % (t, a or 0, b or 0) for t, a, b in zip(tips, o, c)]
        diff = sum(x or 0 for x in o) - sum(x or 0 for x in c)
        head = ("The pile grew by %d" % diff if diff > 0 else "The pile shrank by %d" % -diff
                if diff < 0 else "The pile stayed the same")
        return {"type": "bars", "series": [("Opened", "blue", o), ("Closed", "teal", c)],
                "unit": "", "tips": tip, "head": head}

    if name == "ontime":
        good, late = Counter(), Counter()
        for q in quests.values():
            d, due = _done_on(q), q.get("due")
            if not d or not due:
                continue
            limit = _when("%sT%s" % (due, q.get("due_time") or "23:59"))
            if limit is None:
                continue
            (good if _when(q["done_at"]) <= limit + datetime.timedelta(seconds=59) else late)[d] += 1
        g, b = _per_slot(kind, starts, today, good), _per_slot(kind, starts, today, late)
        tip = ["%s\n%d on time, %d late" % (t, x or 0, y or 0) for t, x, y in zip(tips, g, b)]
        total = sum(x or 0 for x in g) + sum(y or 0 for y in b)
        head = ("%d%% on time" % round(100 * sum(x or 0 for x in g) / total) if total
                else "No finished quests with a deadline")
        return {"type": "bars", "series": [("On time", "teal", g), ("Late", "red", b)],
                "unit": "", "tips": tip, "head": head}

    if name in ("chapter", "category", "weekday"):
        n = Counter()
        for q in quests.values():
            d = _done_on(q)
            if not in_page(d):
                continue
            if name == "chapter":
                n[q.get("chapter", "")] += 1
            elif name == "category":
                n[q.get("category") or NO_CATEGORY] += 1
            else:
                n[d.weekday()] += 1
        if name == "weekday":
            top = max(n.values()) if n else 0
            rows = [(WEEKDAYS[i][:3], n[i], "amber" if n[i] == top and top else "teal")
                    for i in range(7)]
            best = [WEEKDAYS[i] for i in range(7) if n[i] == top and top]
            return {"type": "hbars", "rows": rows,
                    "head": "Busiest: " + ", ".join(best) if best else "Nothing closed in these dates"}
        if name == "chapter":
            names = {c["id"]: c["name"] for c in store.chapters}
            rows = [(names.get(k, "(deleted chapter)"), v, "teal") for k, v in n.most_common()]
        else:
            colours = {c["name"]: c["color"] for c in store.categories}
            rows = [(k, v, colours.get(k, "muted")) for k, v in n.most_common()]
        return {"type": "hbars", "rows": rows,
                "head": _plural(sum(n.values()), "quest") + " closed" if n else "Nothing closed in these dates"}

    if name == "streak":
        closed = {d for d in (_done_on(q) for q in quests.values()) if d}
        now, best, best_end = streaks(closed, today)
        items = [(_plural(now, "day"), "current streak (weekends don't break it)"),
                 (_plural(best, "day"), "best streak" + (", until %s" % best_end.strftime("%d %b %Y")
                                                          if best_end else ""))]
        return {"type": "big", "items": items, "head": "Days in a row with a quest closed"}

    if name == "hours":
        days = today_from_store(store, today, days)
        vals, marks, tip = [], [], []
        for s, t in zip(starts, tips):
            ds = [d for d in slot_days(kind, s, today) if d in days]
            arr = [days[d]["arrived"] for d in ds if days[d].get("arrived") is not None]
            over = [days[d]["overtime"] for d in ds if days[d].get("overtime")]
            vals.append(round(sum(arr) / len(arr)) if arr else None)
            marks.append(bool(over))
            lines = [t]
            if arr:
                lines.append(("Arrived %s" if len(arr) == 1 else "Arrived %s on average")
                             % _hhmm(vals[-1]))
            if over:
                lines.append("Overtime: until %s" % over[0] if len(over) == 1 and kind == "day"
                             else "Overtime: %s" % _plural(len(over), "day"))
            if len(lines) == 1:
                lines.append("No arrival time")
            tip.append("\n".join(lines))
        got = [v for v in vals if v is not None]
        lo = (min(got) // 60) * 60 if got else 7 * 60
        hi = max(lo + 60, -(-max(got) // 60) * 60) if got else 10 * 60
        n_over = sum(1 for d, v in days.items() if in_page(d) and v.get("overtime"))
        return {"type": "line", "values": vals, "marks": marks, "lo": lo, "hi": hi, "tips": tip,
                "head": "Overtime (amber mark): %s" % _plural(n_over, "day")}
    raise ValueError(name)


def streaks(closed_days, today):
    """(current streak, best streak, the day the best one ended) in days with a quest closed.
    A weekend day never breaks a streak (it adds to it when something was closed), and
    today doesn't break it before it is over."""
    if not closed_days:
        return 0, 0, None
    best = run = 0
    best_end = None
    d, end = min(closed_days), today
    while d <= end:
        if d in closed_days:
            run += 1
            if run > best:
                best, best_end = run, d
        elif d.weekday() < 5 and d != today:
            run = 0
        d += datetime.timedelta(days=1)
    return run, best, best_end
