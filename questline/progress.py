"""The Progress page's numbers (v0.25, Ctrl+P). No Qt.

Quests closed come from each quest's `done_at`; productivity and feeling from the end-of-day
answers in the day log (questline_log.txt). Worked out only while the page is open."""
import calendar
import datetime
import os
import re
from collections import Counter

from .endday import FEELINGS, split_entries

KINDS = ("day", "week", "month", "year")
TAB_NAMES = {"day": "Daily", "week": "Weekly", "month": "Monthly", "year": "Yearly"}
SPAN = {"day": 14, "week": 12, "month": 12, "year": 5}     # bars on one page
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
FEEL_NAMES = [label for _k, _e, label in FEELINGS]          # 1 Stressed ... 4 Good
PROD_RE = re.compile(r"Productivity:.*\((\d+) of (\d+)\)")
FEEL_RE = re.compile(r"Feeling:\s*\S*\s*(\w+)")


# ---- where the numbers come from
def closed_days(quests):
    """Counter of date -> quests finished that day (counted like the day log and the report)."""
    out = Counter()
    for q in quests.values():
        if not q.get("done"):
            continue
        try:
            out[datetime.datetime.fromisoformat(q.get("done_at") or "").date()] += 1
        except (TypeError, ValueError):
            pass
    return out


def parse_log(text):
    """date -> (productivity 1-5 or None, feeling 1-4 or None), for days that were answered.
    v0.14 answers (4 steps) are stretched onto 1-5."""
    out = {}
    for entry in split_entries(text)[1]:
        try:
            day = datetime.date.fromisoformat(entry[:10])
        except ValueError:
            continue
        prod = feel = None
        m = PROD_RE.search(entry)
        if m:
            n, of = int(m.group(1)), int(m.group(2))
            if 1 <= n <= of and of > 1:
                prod = 1 + (n - 1) * 4 / (of - 1)
        m = FEEL_RE.search(entry)
        if m and m.group(1) in FEEL_NAMES:
            feel = FEEL_NAMES.index(m.group(1)) + 1
        if prod is not None or feel is not None:
            out[day] = (prod, feel)
    return out


def read_log(path):
    """The day log's answers; a missing or unreadable log is simply empty."""
    if not os.path.exists(path):
        return {}
    try:
        with open(path, "r", encoding="utf-8-sig") as f:
            return parse_log(f.read())
    except (OSError, UnicodeDecodeError):
        return {}


# ---- periods
def period_start(kind, d):
    if kind == "week":
        return d - datetime.timedelta(days=d.weekday())         # Monday
    if kind == "month":
        return d.replace(day=1)
    if kind == "year":
        return d.replace(month=1, day=1)
    return d


def shift(kind, d, n):
    """The start of the period n periods after the one holding `d`."""
    d = period_start(kind, d)
    if kind == "day":
        return d + datetime.timedelta(days=n)
    if kind == "week":
        return d + datetime.timedelta(weeks=n)
    if kind == "month":
        m = d.year * 12 + d.month - 1 + n
        return datetime.date(m // 12, m % 12 + 1, 1)
    return datetime.date(d.year + n, 1, 1)


def period_end(kind, start):
    """The last day of the period starting at `start`."""
    return shift(kind, start, 1) - datetime.timedelta(days=1)


def bar_label(kind, start, today):
    if kind == "day":
        return "Today" if start == today else "%d %s" % (start.day, MONTHS[start.month - 1])
    if kind == "week":
        return "%d %s" % (start.day, MONTHS[start.month - 1])
    if kind == "month":
        return MONTHS[start.month - 1] + (" %d" % start.year if start.month == 1 else "")
    return str(start.year)


def long_label(kind, start):
    """For the hover tip: 'Mon 14 Dec 2026', 'Week of 14 Dec 2026', 'December 2026', '2026'."""
    if kind == "day":
        return "%s %d %s %d" % (start.strftime("%a"), start.day, MONTHS[start.month - 1], start.year)
    if kind == "week":
        return "Week of %d %s %d" % (start.day, MONTHS[start.month - 1], start.year)
    if kind == "month":
        return "%s %d" % (calendar.month_name[start.month], start.year)
    return str(start.year)


def window(kind, end):
    """The period starts shown on one page, oldest first, the last one holding `end`."""
    last = period_start(kind, end)
    return [shift(kind, last, i - SPAN[kind] + 1) for i in range(SPAN[kind])]


def _mean(values):
    values = [v for v in values if v is not None]
    return sum(values) / len(values) if values else None


def compute(kind, end, closed, answers, today):
    """Everything the page shows for one page of `kind` ending at the period holding `end`.

    closed: closed_days(); answers: read_log(). Days after today count nothing."""
    bars = []
    starts = window(kind, end)
    for s in starts:
        e = min(period_end(kind, s), today)
        days = [s + datetime.timedelta(days=i) for i in range((e - s).days + 1)] if e >= s else []
        prods = [answers[d][0] for d in days if d in answers]
        feels = [answers[d][1] for d in days if d in answers]
        bars.append({"start": s, "label": bar_label(kind, s, today),
                     "tip": long_label(kind, s),
                     "closed": sum(closed.get(d, 0) for d in days),
                     "prod": _mean(prods), "feel": _mean(feels),
                     "now": s <= today <= period_end(kind, s), "future": s > today})
    first, last = starts[0], period_end(kind, starts[-1])
    span_days = (last - first).days + 1
    prev = sum(n for d, n in closed.items()
               if first - datetime.timedelta(days=span_days) <= d < first)
    shown = [b for b in bars if not b["future"]]
    counts = [b["closed"] for b in shown]
    in_page = [answers[d] for d in answers if first <= d <= min(last, today)]
    feelings = Counter(round(f) for _p, f in in_page if f is not None)
    common = max(sorted(feelings), key=lambda k: feelings[k]) if feelings else None
    return {
        "bars": bars,
        "first": first, "last": last,
        "total": sum(counts), "before": prev,
        "top": max(counts) if counts else 0,
        "average": sum(counts) / len(counts) if counts else 0,
        "prod": _mean([p for p, _f in in_page]),
        "feel": FEEL_NAMES[common - 1] if common else "",
        "answered": len(in_page),
        "has_next": period_start(kind, end) < period_start(kind, today),
    }


def range_text(kind, first, last):
    """'3 Dec – 16 Dec 2026', 'Jan 2026 – Dec 2026', '2022 – 2026'."""
    if kind == "year":
        return "%d – %d" % (first.year, last.year)
    if kind == "month":
        return "%s %d – %s %d" % (MONTHS[first.month - 1], first.year, MONTHS[last.month - 1], last.year)
    left = "%d %s" % (first.day, MONTHS[first.month - 1])
    if first.year != last.year:
        left += " %d" % first.year
    return "%s – %d %s %d" % (left, last.day, MONTHS[last.month - 1], last.year)
