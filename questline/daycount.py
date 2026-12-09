"""Day numbers (Phase 18): how many quests and tasks were opened, closed and cancelled.

Counted from the dates already in quests.json (quests: created / done_at / cancelled; tasks:
added / done_at, collected since format v8). Only when the day log is written or the Excel
report is saved, never on every click. Deleted quests and tasks are gone, so they aren't
counted. No Qt."""

import datetime

KEYS = ("q_opened", "q_closed", "q_cancelled", "t_added", "t_ticked")
WEEK = 7                    # "last 7 days" = today and the 6 days before it


def _day(s):
    if not s or not isinstance(s, str):
        return None
    try:
        return datetime.datetime.fromisoformat(s).date()
    except ValueError:
        return None


def count(quests, first, last, keep=None):
    """{key: number} for the days `first` .. `last` (dates, both included).
    `keep(q)` returning False leaves a quest and its tasks out (the report's skipped chapters)."""
    n = dict.fromkeys(KEYS, 0)

    def hit(s):
        d = _day(s)
        return d is not None and first <= d <= last

    for q in quests.values():
        if keep is not None and not keep(q):
            continue
        if hit(q.get("created")):
            n["q_opened"] += 1
        if q.get("done") and hit(q.get("done_at")):
            n["q_closed"] += 1
        if hit(q.get("cancelled")):
            n["q_cancelled"] += 1
        for t in q.get("subtasks") or ():
            if not isinstance(t, dict):
                continue
            if hit(t.get("added")):
                n["t_added"] += 1
            if t.get("done") and hit(t.get("done_at")):
                n["t_ticked"] += 1
    return n


def today_and_week(quests, day, keep=None):
    """(numbers for `day`, numbers for the 7 days ending on `day`)."""
    return (count(quests, day, day, keep),
            count(quests, day - datetime.timedelta(days=WEEK - 1), day, keep))


def _n(k, word):
    return "%d %s%s" % (k, word, "" if k == 1 else "s")


def line(n):
    """'opened 3 quests, 5 tasks · closed 2 quests, 7 tasks · cancelled 1 quest'
    (the cancelled part only when something was cancelled)."""
    parts = ["opened %s, %s" % (_n(n["q_opened"], "quest"), _n(n["t_added"], "task")),
             "closed %s, %s" % (_n(n["q_closed"], "quest"), _n(n["t_ticked"], "task"))]
    if n["q_cancelled"]:
        parts.append("cancelled " + _n(n["q_cancelled"], "quest"))
    return " · ".join(parts)
