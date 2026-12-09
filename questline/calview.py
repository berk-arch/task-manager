"""The calendar view's working-out (Phase 19): which days are shown, which quests sit on which
day, and moving a deadline by dragging. No Qt here, so it is easy to test.

Open quests sit on their deadline day. Done quests sit, ticked, on the day they were finished.
Cancelled quests are left out. Nothing here is saved: it only reads `due`, `due_time` and
`done_at`, which already exist, so the file format doesn't change."""
import datetime

from .config import DUE_WEEK_DAYS
from .store import closed, parse_date, DAY_ABBR, MONTH_ABBR

MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August",
          "September", "October", "November", "December"]


def monday(d):
    return d - datetime.timedelta(days=d.weekday())


def shown_days(view, anchor):
    """The dates on screen: 6 whole weeks around the anchor's month, or the anchor's week."""
    if view == "week":
        start, n = monday(anchor), 7
    else:
        start, n = monday(anchor.replace(day=1)), 42
    return [start + datetime.timedelta(days=i) for i in range(n)]


def shift(view, anchor, step):
    """The anchor one page earlier (step -1) or later (+1)."""
    if view == "week":
        return anchor + datetime.timedelta(days=7 * step)
    m = anchor.year * 12 + anchor.month - 1 + step
    return datetime.date(m // 12, m % 12 + 1, 1)


def title(view, anchor):
    """'December 2026', or for a week '7 – 13 Dec 2026'."""
    if view != "week":
        return "%s %d" % (MONTHS[anchor.month - 1], anchor.year)
    a = monday(anchor)
    b = a + datetime.timedelta(days=6)
    if a.year != b.year:
        return "%d %s %d – %d %s %d" % (a.day, MONTH_ABBR[a.month - 1], a.year,
                                        b.day, MONTH_ABBR[b.month - 1], b.year)
    if a.month != b.month:
        return "%d %s – %d %s %d" % (a.day, MONTH_ABBR[a.month - 1], b.day, MONTH_ABBR[b.month - 1],
                                     b.year)
    return "%d – %d %s %d" % (a.day, b.day, MONTH_ABBR[b.month - 1], b.year)


def day_name(d):
    """'Fri 12 Dec' (status messages)."""
    return "%s %d %s" % (DAY_ABBR[d.weekday()], d.day, MONTH_ABBR[d.month - 1])


def done_day(q):
    if not q["done"] or not q["done_at"]:
        return None
    try:
        return datetime.datetime.fromisoformat(q["done_at"]).date()
    except ValueError:
        return None


def quests_in(store, cids):
    """The quests the calendar looks at: the given chapters, or every quest (cids=None)."""
    if cids is None:
        return list(store.quests.values())
    cids = set(cids)
    return [q for q in store.quests.values() if q["chapter"] in cids]


def by_day(store, days, cids, now=None):
    """{date: [qid, ...]} for the shown days. Open quests first (most urgent first), then
    the done ones. One pass over the quests."""
    now = now or datetime.datetime.now()
    first, last = days[0], days[-1]
    open_, done = {}, {}
    for q in quests_in(store, cids):
        if q["cancelled"]:
            continue
        if q["done"]:
            d = done_day(q)
            if d is not None and first <= d <= last:
                done.setdefault(d, []).append((q["done_at"], q["id"]))
            continue
        d = parse_date(q["due"])
        if d is not None and first <= d <= last:
            open_.setdefault(d, []).append(q["id"])
    out = {}
    for d in days:
        ids = sorted(open_.get(d, []), key=lambda qid: store.urgency_key(qid, now))
        ids += [qid for _t, qid in sorted(done.get(d, []))]
        if ids:
            out[d] = ids
    return out


def undated(store, cids):
    """Open quests without a deadline (the side list), in the order they were made."""
    qs = [q for q in quests_in(store, cids) if not closed(q) and not q["due"]]
    qs.sort(key=lambda q: (q.get("created", ""), q["title"].lower()))
    return [q["id"] for q in qs]


def matches(store, qid, f, now=None):
    """Same rules as the Highlight box on the map (window_map.apply_filter)."""
    if not f:
        return True
    q = store.quests[qid]
    status = store.status(qid)
    if f == "__waiting__":
        return bool(q.get("waiting")) and status not in ("done", "cancelled")
    if f == "__jira__":
        return bool(q.get("jira"))
    state = store.due_state(qid, now)
    if f == "__overdue__":
        return state == "overdue"
    if f == "__week__":
        left = store.days_left(qid, now)
        return state != "none" and left is not None and left <= DUE_WEEK_DAYS
    if f == "__high__":
        return q["importance"] >= 2 and status not in ("done", "cancelled")
    if f == "__cancelled__":
        return status == "cancelled"
    return q.get("category", "") == f


def can_move(store, qid):
    """Only open quests can be dragged (done ones sit on the day they were finished)."""
    q = store.quests.get(qid)
    return q is not None and not closed(q)


def move_due(store, qid, day):
    """Give the quest a deadline on `day` (keeping its time), or none (day=None).
    Returns True if something changed."""
    if not can_move(store, qid):
        return False
    q = store.quests[qid]
    new = day.isoformat() if day is not None else ""
    if q["due"] == new:
        return False
    store.set_due(qid, new, q["due_time"] if new else "")
    return True
