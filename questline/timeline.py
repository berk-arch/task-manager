"""The milestone timeline's working-out (v0.27): which milestones are shown, the date range,
the date marks under the line, and where each label goes. No Qt here, so it is easy to test.

A milestone sits on its deadline. Without one it waits in the side list, except when it is
done: then it sits on the day it was finished. Cancelled milestones are left out."""
import datetime

from .calview import matches, done_day, quests_in
from .store import closed, parse_date, MONTH_ABBR

MIN_DAYS, MAX_DAYS = 7, 3660        # how far the wheel zooms in / out
STATES = {"overdue": "overdue", "today": "soon", "soon": "soon", "later": "later"}


def date_text(d, today):
    """'12 Jan', with the year when it is not this one."""
    s = "%d %s" % (d.day, MONTH_ABBR[d.month - 1])
    return s if d.year == today.year else "%s %d" % (s, d.year)


def waits(store, q):
    """Titles of the unfinished quests this one still waits for."""
    if closed(q):
        return []
    return [store.quests[d]["title"] for d in q["deps"]
            if d in store.quests and not closed(store.quests[d])]


def milestones(store, cids, now, highlight=""):
    """(on the line sorted by date, without a date). Each one is a dict the page can paint.
    `cids`: the chapters to look at, None = all."""
    names = {c["id"]: c["name"] for c in store.chapters}
    dated, undated = [], []
    for q in quests_in(store, cids):
        if not q["milestone"] or q["cancelled"]:
            continue
        qid = q["id"]
        day = parse_date(q["due"]) or done_day(q)
        locked = store.status(qid) == "locked"
        state = "done" if q["done"] else STATES.get(store.due_state(qid, now), "later")
        m = {"id": qid, "title": q["title"], "day": day, "state": state, "locked": locked,
             "chapter": names.get(q["chapter"], ""), "waits": waits(store, q),
             "match": matches(store, qid, highlight, now)}
        if day is None:
            undated.append(m)
        else:
            late = (now.date() - day).days
            m["sub"] = date_text(day, now.date()) + (
                " · done" if state == "done" else
                (" · %d day%s late" % (late, "" if late == 1 else "s") if late > 0 else " · late")
                if state == "overdue" else " · locked" if locked else "")
            dated.append(m)
    dated.sort(key=lambda m: (m["day"], m["title"].lower()))
    undated.sort(key=lambda m: m["title"].lower())
    return dated, undated


# ---- the date range: (start, end) as day numbers (floats, so zooming is smooth)
def fit_range(days, today):
    """Everything, today included, with a little room at both ends."""
    lo = min([d.toordinal() for d in days] + [today.toordinal()])
    hi = max([d.toordinal() for d in days] + [today.toordinal()])
    pad = max(3.0, (hi - lo) * 0.04)
    lo, hi = lo - pad, hi + pad
    if hi - lo < 30:
        hi = lo + 30
    return keep_range(lo, hi)


def keep_range(lo, hi):
    """Not too narrow, not too wide, and inside the calendar Python knows."""
    span = min(max(hi - lo, MIN_DAYS), MAX_DAYS)
    lo = (lo + hi) / 2 - span / 2
    lo = min(max(lo, 400.0), datetime.date.max.toordinal() - span - 400.0)
    return lo, lo + span


def zoom(rng, factor, at):
    """Zoom keeping the day `at` where it is. factor < 1 shows fewer days."""
    lo, hi = rng
    span = min(max((hi - lo) * factor, MIN_DAYS), MAX_DAYS)
    part = (at - lo) / (hi - lo)
    lo = at - part * span
    return keep_range(lo, lo + span)


def pan(rng, days):
    return keep_range(rng[0] + days, rng[1] + days)


def ticks(rng, width, room=62):
    """[(day number, label)] for the date marks: days, weeks, months or years, whichever
    leaves about `room` pixels for each label."""
    lo, hi = rng
    per_day = width / (hi - lo)
    out = []
    for step in (1, 2, 7, 14):
        if step * per_day >= room:
            d = int(lo) + 1
            if step > 1:                                # weeks start on Monday
                d += (-(d - 1)) % (step if step > 2 else 2)
            while d <= hi:
                day = datetime.date.fromordinal(d)
                out.append((d, "%d %s" % (day.day, MONTH_ABBR[day.month - 1])))
                d += step
            return out
    step = next((s for s in (1, 2, 3, 6, 12, 24) if s * 30.4 * per_day >= room), 60)
    first = datetime.date.fromordinal(int(lo))
    m = first.year * 12 + first.month - 1
    m += -m % step
    while True:
        day = datetime.date(m // 12, m % 12 + 1, 1)
        if day.toordinal() > hi:
            return out
        if day.toordinal() >= lo:
            name = MONTH_ABBR[day.month - 1]
            out.append((day.toordinal(), str(day.year) if step >= 12 else
                        "%s %d" % (name, day.year) if day.month == 1 or not out else name))
        m += step


def place(spans, up, down):
    """Where each label goes so none overlap. `spans` = [(left, right)] sorted by left; `up` /
    `down` = how many rows fit above / below the line. Returns [(side, row) or None]:
    side -1 above, 1 below; row 0 is next to the line; None = no room (only a small diamond).

    Worked from the right: a label's thin line down to the axis then never cuts through a
    label, as long as it takes a row outside the ones it overlaps. When those rows run out,
    any free row will do."""
    out = [None] * len(spans)
    for i in range(len(spans) - 1, -1, -1):
        left, right = spans[i]
        best = spare = None
        for side, rows in ((-1, up), (1, down)):
            near = {out[j][1] for j in range(i + 1, len(spans))
                    if out[j] and out[j][0] == side and spans[j][0] < right}
            clean = max(near) + 1 if near else 0
            if clean < rows and (best is None or clean < best[1]):
                best = (side, clean)
            free = next((r for r in range(rows) if r not in near), None)
            if free is not None and (spare is None or free < spare[1]):
                spare = (side, free)
        out[i] = best or spare
    return out
