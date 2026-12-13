"""Team overview (v0.23.4): the small read-only summary each person shares. No Qt.

Only the chapters a person ticked in Team > Share... are in it, and from them only the open
quests: title, locked / waiting, deadline, importance, who sent it or who has it. Notes, tasks
and closed quests stay on their PC.

From v0.23.5 the file (people/<name>/overview.json, written by teamlock.publish in the
background helper) has two parts:
- "sent": open quests sent between colleagues (to me or from me), readable by the whole team in
  Their quests (`build_sent`, `public`);
- "private": the shared chapters (`build`), locked so that only the admin opens them.
"""
import datetime

from .config import INBOX
from .store import closed, nice_date, parse_date, sent_away

FORMAT = 1
MAX_PER_CHAPTER = 100       # a chapter with more open quests lists the first 100 (+ "N more")


def shareable(store):
    """(chapter id, name) of every chapter that can be shared: all but the Inbox."""
    return [(c["id"], c["name"]) for c in store.chapters if c["id"] != INBOX]


def build(store, chapter_ids, name):
    """The summary of the chosen chapters (without the time: see `same`)."""
    out = []
    wanted = set(chapter_ids)
    for cid, cname in shareable(store):
        if cid not in wanted:
            continue
        done, total = store.progress(cid)
        rows = []
        for q in store.chapter_quests(cid):
            if closed(q):
                continue
            rows.append(_row(store, q))
        rows.sort(key=lambda r: (r["due"] == "", r["due"], -r["importance"], r["title"].lower()))
        out.append({"name": cname, "done": done, "total": total,
                    "quests": rows[:MAX_PER_CHAPTER], "more": max(0, len(rows) - MAX_PER_CHAPTER)})
    return {"format": FORMAT, "name": name, "chapters": out}


def _row(store, q):
    return {"title": q["title"],
            "state": "waiting" if q["waiting"] else store.status(q["id"]),
            "due": q["due"], "due_time": q["due_time"],
            "importance": q["importance"],
            "from": q.get("from_name", ""),
            "with": q["sent_to"] if sent_away(q) else ""}


def build_sent(store):
    """The open quests sent between colleagues (v0.23.5): sent to me, or sent by me and still
    with them. Grouped by chapter. Not locked: the whole team can follow them."""
    out = []
    for c in store.chapters:
        rows = [_row(store, q) for q in store.chapter_quests(c["id"])
                if not closed(q) and (q.get("from_name") or sent_away(q))]
        if rows:
            rows.sort(key=lambda r: (r["due"] == "", r["due"], -r["importance"],
                                     r["title"].lower()))
            out.append({"name": c["name"], "quests": rows[:MAX_PER_CHAPTER],
                        "more": max(0, len(rows) - MAX_PER_CHAPTER)})
    return out


def public(d):
    """What everyone may see of someone's file: their sent quests, as a summary (chapters
    without "done of total"). None for a file from before v0.23.5 (plain shared chapters,
    not shown any more) or a bad one."""
    if not isinstance(d, dict) or d.get("format") != 2 or not isinstance(d.get("sent"), list):
        return None
    out = {"name": d.get("name", ""), "updated": d.get("updated", ""), "chapters": d["sent"]}
    return out if valid(out) else None


def valid(d):
    """A summary read from the team folder (someone else's file: check every part)."""
    if not isinstance(d, dict) or not isinstance(d.get("chapters"), list):
        return False
    for c in d["chapters"]:
        if not (isinstance(c, dict) and isinstance(c.get("name"), str)
                and isinstance(c.get("quests"), list)
                and all(isinstance(c.get(k, 0), int) for k in ("done", "total", "more"))):
            return False
        for q in c["quests"]:
            if not (isinstance(q, dict) and isinstance(q.get("title"), str)
                    and all(isinstance(q.get(k, ""), str)          # v0.23.9: every part the
                            for k in ("due", "due_time", "from", "with"))   # windows use
                    and isinstance(q.get("importance", 1), int)):
                return False
    return True


def is_late(q, now):
    """Past its deadline at `now` (the reader's clock, not the writer's)."""
    d = parse_date(q.get("due", ""))
    if d is None:
        return False
    if d < now.date():
        return True
    if d == now.date() and q.get("due_time"):
        try:
            h, m = (int(x) for x in q["due_time"].split(":"))
            return now.time() > datetime.time(h, m)
        except ValueError:
            return False
    return False


def due_text(q, now):
    d = parse_date(q.get("due", ""))
    if d is None:
        return ""
    delta = (d - now.date()).days
    if delta < 0:
        return "%d day%s late" % (-delta, "" if delta == -1 else "s")
    text = nice_date(d, now.date())
    if q.get("due_time"):
        text += " " + q["due_time"]
    return text


def updated_text(d, now):
    """ "today 10:20", "yesterday 16:05", "3 Dec 09:10", or "" (when it was written)."""
    try:
        t = datetime.datetime.strptime(d.get("updated", ""), "%Y-%m-%d %H:%M")
    except (AttributeError, TypeError, ValueError):
        return ""
    days = (now.date() - t.date()).days
    day = "today" if days == 0 else "yesterday" if days == 1 else t.strftime("%d %b").lstrip("0")
    return "%s %s" % (day, t.strftime("%H:%M"))


def counts(d, now):
    """(open, overdue) over all shared chapters, or (None, None) when nothing is shared."""
    if not valid(d) or not d["chapters"]:
        return None, None
    qs = [q for c in d["chapters"] for q in c["quests"]]
    more = sum(c.get("more", 0) for c in d["chapters"] if isinstance(c.get("more", 0), int))
    return len(qs) + more, sum(1 for q in qs if is_late(q, now))
