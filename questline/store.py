"""Quest data, the rules that act on it, file I/O and undo history.

Pure Python (no Qt), so it can be tested without a display.
"""
import os
import json
import time
import uuid
import shutil
import datetime
from urllib.parse import urlsplit

from .config import (SCHEMA_VERSION, NODE_W, NODE_H, INBOX, LOOSE, UNDO_LIMIT, UNDO_MAX_MB,
                     UNDO_MIN_STEPS,
                     UNDO_MERGE_SECONDS, DEFAULT_CATEGORIES, EXTRA_COLORS,
                     PORT_MATCH, MAIN_PORTS, SIDE_PORTS,
                     IMPORTANCE, DEFAULT_IMPORTANCE, DUE_SOON_DAYS)

# Fixed English names so labels don't depend on the work PC's locale settings.
DAY_ABBR = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
MONTH_ABBR = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def parse_date(s):
    """'YYYY-MM-DD' -> date, anything else -> None."""
    try:
        return datetime.datetime.strptime(s, "%Y-%m-%d").date()
    except (TypeError, ValueError):
        return None


def parse_time(s):
    """'HH:MM' -> time, anything else -> None."""
    try:
        return datetime.datetime.strptime(s, "%H:%M").time()
    except (TypeError, ValueError):
        return None


def nice_date(d, today):
    """Short human date: 'Today', 'Tomorrow', 'Fri', '5 Dec', '5 Dec 2027'."""
    delta = (d - today).days
    if delta == 0:
        return "Today"
    if delta == 1:
        return "Tomorrow"
    if delta == -1:
        return "Yesterday"
    if 1 < delta < 7:
        return DAY_ABBR[d.weekday()]
    s = "%d %s" % (d.day, MONTH_ABBR[d.month - 1])
    return s if d.year == today.year else s + " %d" % d.year


def valid_url(s):
    """True for a web address Questline may hand to the browser: http(s)://host..."""
    try:
        u = urlsplit(s.strip())
    except (ValueError, AttributeError):
        return False
    return u.scheme.lower() in ("http", "https") and bool(u.netloc) and " " not in s.strip()


def new_id():
    return uuid.uuid4().hex[:8]


def now_iso():
    return datetime.datetime.now().replace(microsecond=0).isoformat()


def default_categories():
    return [{"name": n, "color": c} for n, c in DEFAULT_CATEGORIES]


QUEST_DEFAULTS = {          # every quest has these fields; older files get them filled in
    "title": "Untitled quest",
    "desc": "",
    "kind": "main",
    "done": False,
    "x": 0,
    "y": 0,
    "deps": [],
    "subtasks": [],
    "category": "",
    "waiting": False,
    "waiting_on": "",
    "created": "",
    "done_at": "",
    "due": "",                  # "YYYY-MM-DD" or ""          (format v4)
    "due_time": "",             # "HH:MM" or ""               (format v4)
    "importance": DEFAULT_IMPORTANCE,   # index into IMPORTANCE   (format v4)
    "jira": False,              # this quest is also a Jira task           (format v5)
    "jira_url": "",             # its web address (http/https) or ""       (format v5)
    "remind_at": "",            # "YYYY-MM-DDTHH:MM" or "": a reminder you set   (format v6)
    "cancelled": "",            # when it was cancelled (like done_at), "" = not   (format v8)
    "cancel_note": "",          # why (optional, one line)                        (format v8)
    # Team (format v9, v0.23.1). One id links the sender's quest and the receiver's copy.
    "team_id": "",              # "" = never sent or received
    "from_name": "",            # received: who sent it
    "incoming": False,          # received and not answered yet (waits in the Inbox)
    "sent_to": "",              # sent: who it went to
    "sent_state": "",           # sent: "waiting", "accepted", "declined", "done", "cancelled",
                                # "returned" (sent back to me, v0.23.7)
    "sent_at": "",              # sent: when
    # Done when / Result (format v10, v0.24.3): what finishing it needs, and what came of it.
    "done_when_on": False,      # the boxes are open in the panel
    "done_when": "",            # what is required to finish it (travels with a sent quest)
    "result": "",               # what was found / delivered (comes back with "done")
    "milestone": False,         # shown on the milestone timeline   (format v11, v0.27)
}
SENT_STATES = ("waiting", "accepted", "declined", "done", "cancelled", "returned")
TASK_DEFAULTS = {"text": "", "done": False,
                 "added": "",               # when the task was added   (format v8; "" = before)
                 "done_at": ""}             # when it was ticked, "" = not ticked


def new_task(text, done=False):
    """A task (row in a quest's task list) added now."""
    return {"text": text, "done": bool(done), "added": now_iso(),
            "done_at": now_iso() if done else ""}


def set_task_done(task, done):
    task["done"] = bool(done)
    task["done_at"] = now_iso() if done else ""


def sent_away(q):
    """Sent to a teammate who has it now (waiting for their answer, or accepted)."""
    return bool(q.get("sent_to")) and q.get("sent_state") in ("waiting", "accepted")


def closed(q):
    """Done or cancelled: out of the way (doesn't block, isn't open)."""
    return bool(q["done"] or q.get("cancelled"))
REMINDED_KEEP_DAYS = 45         # fired-reminder records older than this are forgotten


def parse_stamp(s):
    """'YYYY-MM-DDTHH:MM' -> datetime, anything else -> None."""
    try:
        return datetime.datetime.strptime(s, "%Y-%m-%dT%H:%M")
    except (TypeError, ValueError):
        return None


class NewerFormatError(Exception):
    """The file comes from a newer Questline. We refuse to touch it."""


class FileBusyError(Exception):
    """quests.json exists but another program won't let us read it (v0.23.9). We refuse to
    start rather than show the sample quests and later save them over the real file."""


def detect_version(data):
    if "version" in data:
        return int(data["version"])
    return 2 if "categories" in data else 1


def migrate(data):
    """Bring a loaded file (any older layout) up to SCHEMA_VERSION and repair
    anything inconsistent. Returns a new dict; never modifies the input."""
    data = json.loads(json.dumps(data))
    ver = detect_version(data)
    if ver > SCHEMA_VERSION:
        raise NewerFormatError("quests.json was written by a newer Questline (format %d, this is %d)"
                         % (ver, SCHEMA_VERSION))
    # v1 -> v2: categories + waiting flags.   v2 -> v3: created / done_at timestamps.
    # v3 -> v4: due / due_time / importance.  v4 -> v5: jira / jira_url.
    # v5 -> v6: remind_at per quest, plus "reminded" (which reminders have already been shown).
    # v6 -> v7: "focus" (today's focus list + arrival time) and "daily" (what was asked today).
    # v7 -> v8: cancelled / cancel_note per quest; tasks get added / done_at.
    # v8 -> v9: team_id / from_name / incoming / sent_to / sent_state / sent_at per quest.
    # v9 -> v10: done_when_on / done_when / result per quest.
    # v10 -> v11: milestone per quest.
    # All handled by filling in defaults below.
    if not data.get("categories"):
        data["categories"] = default_categories()

    chapters, seen = [], set()
    for c in data.get("chapters", []):
        if isinstance(c, dict) and c.get("id") and c["id"] not in seen:
            seen.add(c["id"])
            c.setdefault("name", "Chapter")
            c["special"] = c["id"] in (INBOX, LOOSE)
            chapters.append(c)
    data["chapters"] = chapters
    chapter_ids = seen | {INBOX, LOOSE}

    quests = {}
    for q in data.get("quests", []):
        if not isinstance(q, dict) or not q.get("id") or q["id"] in quests:
            continue
        for k, v in QUEST_DEFAULTS.items():
            if k not in q:
                q[k] = list(v) if isinstance(v, list) else v
        if q.get("chapter") not in chapter_ids:
            q["chapter"] = LOOSE
        if q["kind"] not in ("main", "side"):
            q["kind"] = "main"
        if parse_date(q["due"]) is None:
            q["due"] = ""
        if not q["due"] or parse_time(q["due_time"]) is None:
            q["due_time"] = ""
        try:
            q["importance"] = min(max(int(q["importance"]), 0), len(IMPORTANCE) - 1)
        except (TypeError, ValueError):
            q["importance"] = DEFAULT_IMPORTANCE
        q["jira"] = bool(q["jira"])
        q["milestone"] = q["milestone"] is True
        url = q["jira_url"].strip() if isinstance(q["jira_url"], str) else ""
        q["jira_url"] = url if valid_url(url) else ""
        if parse_stamp(q["remind_at"]) is None:
            q["remind_at"] = ""
        for k in ("cancelled", "cancel_note", "team_id", "from_name", "sent_to", "sent_state",
                  "sent_at", "done_when", "result"):
            if not isinstance(q[k], str):
                q[k] = ""
        q["incoming"] = bool(q["incoming"]) and bool(q["team_id"] and q["from_name"])
        q["done_when_on"] = bool(q["done_when_on"]) or bool(q["done_when"] or q["result"])
        if not q["team_id"]:
            q["from_name"] = ""
        if not (q["team_id"] and q["sent_to"]) or q["sent_state"] not in SENT_STATES:
            q["sent_to"] = q["sent_state"] = q["sent_at"] = ""
        if q["done"]:
            q["cancelled"] = q["cancel_note"] = ""      # never both
        elif not q["cancelled"]:
            q["cancel_note"] = ""
        tasks = []
        for t in q["subtasks"] if isinstance(q["subtasks"], list) else []:
            if isinstance(t, str):
                t = {"text": t}
            if not isinstance(t, dict):
                continue
            for k, v in TASK_DEFAULTS.items():
                if not isinstance(t.get(k), type(v)):
                    t[k] = bool(t[k]) if k == "done" and k in t else v
            if not t["done"]:
                t["done_at"] = ""
            tasks.append(t)
        q["subtasks"] = tasks
        quests[q["id"]] = q
    for q in quests.values():           # drop links to quests that no longer exist
        deps = []
        for d in q["deps"]:
            if d in quests and d != q["id"] and d not in deps:
                deps.append(d)
        q["deps"] = deps
        if q["kind"] == "side" and len(q["deps"]) > 1:
            q["deps"] = q["deps"][:1]
    data["quests"] = list(quests.values())
    rem = data.get("reminded")
    data["reminded"] = ({k: v for k, v in rem.items() if isinstance(k, str) and isinstance(v, str)}
                        if isinstance(rem, dict) else {})
    data["focus"] = clean_focus(data.get("focus"), quests)
    data["daily"] = clean_daily(data.get("daily"))
    data["version"] = SCHEMA_VERSION
    return data


def _id_list(v, quests):
    out = []
    for qid in v if isinstance(v, list) else []:
        if isinstance(qid, str) and qid in quests and qid not in out:
            out.append(qid)
    return out


def clean_focus(f, quests):
    """Today's focus list: {date, ids (in picked order), arrived 'HH:MM', carry (yesterday's
    unfinished picks, pre-ticked in the next morning window)}. Unknown quests are dropped."""
    f = f if isinstance(f, dict) else {}
    date = f.get("date") if parse_date(f.get("date")) is not None else ""
    arrived = f.get("arrived") if parse_time(f.get("arrived")) is not None else ""
    return {"date": date or "", "ids": _id_list(f.get("ids"), quests),
            "arrived": arrived or "", "carry": _id_list(f.get("carry"), quests)}


DAILY_DEFAULTS = {"morning_asked": "",     # date the morning window was answered (Done / Later)
                  "msg_day": "", "msg_kind": "", "msg_idx": -1,   # the day's greeting
                  # end of day (Phase 12, see endday.py): the finish window's state and answer
                  "end_day": "", "end_next": "", "end_answered": False,
                  "end_mood": "", "end_feel": "", "end_note": "", "end_overtime": "",
                  "end_msg_day": "", "end_msg_idx": -1}


def clean_daily(d):
    d = d if isinstance(d, dict) else {}
    out = dict(DAILY_DEFAULTS)
    for k in ("morning_asked", "msg_day"):
        if parse_date(d.get(k)) is not None:
            out[k] = d[k]
    if d.get("msg_kind") in ("weekday", "weekend"):
        out["msg_kind"] = d["msg_kind"]
    if isinstance(d.get("msg_idx"), int) and not isinstance(d.get("msg_idx"), bool):
        out["msg_idx"] = d["msg_idx"]
    if parse_date(d.get("end_day")) is not None:
        out["end_day"] = d["end_day"]
    for k in ("end_next", "end_overtime"):
        if parse_time(d.get(k)) is not None:
            out[k] = d[k]
    out["end_answered"] = d.get("end_answered") is True
    if d.get("end_mood") in ("very_slow", "light", "steady", "productive", "very_productive",
                             "relaxing", "chill", "medium", "high"):      # the last 4: v0.14
        out["end_mood"] = d["end_mood"]
    if d.get("end_feel") in ("good", "okay", "tired", "stressed"):
        out["end_feel"] = d["end_feel"]
    if parse_date(d.get("end_msg_day")) is not None:
        out["end_msg_day"] = d["end_msg_day"]
    if isinstance(d.get("end_msg_idx"), int) and not isinstance(d.get("end_msg_idx"), bool):
        out["end_msg_idx"] = d["end_msg_idx"]
    if isinstance(d.get("end_note"), str):
        out["end_note"] = d["end_note"][:500]
    return out


class Store:
    """All quest data + the rules (dependencies, unlocking, inserting, moving)."""

    def __init__(self, path):
        self.path = path
        self.chapters = []
        self.quests = {}
        self.categories = []
        self.reminded = {}          # reminder key -> when it was shown (never part of undo)
        self.focus = clean_focus(None, {})      # today's focus list (part of undo)
        self.daily = dict(DAILY_DEFAULTS)       # what was asked today (never part of undo)
        self.load_warning = ""      # shown to the user once after start-up
        self.listeners = []         # told when quests are finished / cancelled / deleted
        self.load()

    # ---- file handling
    def read_text(self, path, _sleep=time.sleep):
        """The file's text. Another program holding it (antivirus, a backup or sync tool) is
        waited for briefly, like save() does; still held: FileBusyError (v0.23.9)."""
        for delay in self.SAVE_RETRY_DELAYS + (None,):
            try:
                with open(path, "r", encoding="utf-8") as f:
                    return f.read()
            except OSError as e:
                if delay is None:
                    raise FileBusyError(
                        "Questline can't open quests.json: another program is using it (%s).\n"
                        "Close that program (or wait a moment) and start Questline again."
                        % (e.strerror or e)) from e
                _sleep(delay)

    def load(self, _sleep=time.sleep):
        data = None
        if os.path.exists(self.path):
            try:
                raw = json.loads(self.read_text(self.path, _sleep))
                data = migrate(raw)
            except (NewerFormatError, FileBusyError):
                raise                   # leave the file alone; the app refuses to start
            except Exception as e:      # damaged: set it aside, never overwrite it
                data = self.load_damaged(e)
            else:                       # read fine: the backup copies (a copy that fails, e.g.
                try:                    # a read-only .bak, is no reason to doubt the file)
                    if detect_version(raw) != SCHEMA_VERSION:   # the original, before upgrading
                        shutil.copyfile(self.path, self.path + ".v%d.bak" % detect_version(raw))
                    shutil.copyfile(self.path, self.path + ".bak")
                except OSError:
                    pass
        if data is None:
            self.make_sample()
        else:
            self.load_state(data)

    def load_damaged(self, err):
        """quests.json can't be read as quests: keep it as quests.json.broken-..., then use
        quests.json.bak (the copy made at the last start) if that one is fine (v0.23.9).
        Before, the sample quests were shown and the good .bak was replaced at the next start."""
        broken = self.path + ".broken-" + datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
        n = 1
        while os.path.exists(broken):           # never replace an earlier broken copy
            n += 1
            broken = broken.split("~")[0] + "~%d" % n
        try:
            os.replace(self.path, broken)
            kept = "It was kept as:\n%s" % broken
        except OSError:
            kept = "It was left where it is."
        bak = self.path + ".bak"
        try:
            data = migrate(json.loads(self.read_text(bak)))
        except NewerFormatError:
            raise
        except Exception:
            data = None
        if data is not None:
            when = datetime.datetime.fromtimestamp(os.path.getmtime(bak))
            self.load_warning = ("Your quests file could not be read (%s).\n%s\n\n"
                                 "Your quests were brought back from the backup copy "
                                 "quests.json.bak, made when Questline started on %s. "
                                 "Changes after that are missing." % (
                                     err, kept, when.strftime("%d %b %Y at %H:%M")))
            return data
        if os.path.exists(bak):                         # keep the (also bad) backup too
            try:
                shutil.copyfile(bak, broken + ".bak")
            except OSError:
                pass
        self.load_warning = ("Your quests file could not be read (%s).\n%s\n\n"
                             "The backup copy quests.json.bak could not be used either, so "
                             "Questline starts with the sample quests." % (err, kept))
        return None

    def load_state(self, data):
        has_reminded = "reminded" in data   # undo snapshots leave it out: keep what was shown
        has_daily = "daily" in data
        data = migrate(data)
        if has_reminded:
            self.reminded = data["reminded"]
        if has_daily:
            self.daily = data["daily"]
        self.focus = data["focus"]
        self.chapters = data["chapters"]
        self.quests = {q["id"]: q for q in data["quests"]}
        self.categories = [dict(c) for c in data["categories"]]
        self.ensure_special()

    def to_dict(self, with_reminded=True):
        d = {"version": SCHEMA_VERSION, "categories": self.categories,
             "chapters": self.chapters, "quests": list(self.quests.values()),
             "focus": self.focus}
        if with_reminded:
            d["reminded"] = self.reminded
            d["daily"] = self.daily
        return d

    def snapshot(self):
        """Undo state. Leaves out which reminders were shown and what was asked today, so undo
        never shows one again."""
        return json.dumps(self.to_dict(with_reminded=False), sort_keys=True, ensure_ascii=False)

    def mark_reminded(self, keys, now=None):
        now = now or datetime.datetime.now()
        stamp = now.replace(microsecond=0).isoformat()
        for k in keys:
            self.reminded[k] = stamp
        old = (now - datetime.timedelta(days=REMINDED_KEEP_DAYS)).isoformat()
        self.reminded = {k: v for k, v in self.reminded.items()
                         if v >= old or self.still_set(k)}

    def still_set(self, key):
        """An "at:<id>:<time>" key whose quest still has that reminder time: kept however old,
        or the reminder would come up again every 45 days (v0.23.9)."""
        if not key.startswith("at:"):
            return False
        _, qid, when = key.split(":", 2)
        q = self.quests.get(qid)
        return q is not None and q["remind_at"] == when

    def reminder_waiting(self, qid):
        """True while the quest has a reminder that has not come up yet."""
        q = self.quests[qid]
        return (bool(q["remind_at"]) and not q["done"]
                and "at:%s:%s" % (qid, q["remind_at"]) not in self.reminded)

    def short_stamp(self, stamp, now=None):
        """'2026-11-30T09:00' -> 'Tomorrow 09:00' / 'Tue 09:00' / '5 Dec 09:00'."""
        t = parse_stamp(stamp)
        if t is None:
            return ""
        today = (now or datetime.datetime.now()).date()
        return "%s %s" % (nice_date(t.date(), today), t.strftime("%H:%M"))

    def long_stamp(self, stamp):
        t = parse_stamp(stamp)
        if t is None:
            return ""
        return "%s %d %s %d, %s" % (DAY_ABBR[t.weekday()], t.day, MONTH_ABBR[t.month - 1], t.year,
                                    t.strftime("%H:%M"))

    def set_reminder(self, qid, when):
        """when: datetime, 'YYYY-MM-DDTHH:MM' or '' / None to remove."""
        if isinstance(when, datetime.datetime):
            when = when.strftime("%Y-%m-%dT%H:%M")
        if when and parse_stamp(when) is None:
            raise ValueError("not a reminder time: %r" % when)
        self.quests[qid]["remind_at"] = when or ""

    # On Windows, antivirus / the search indexer / editors watching the folder can hold the
    # file open for a moment right after a save. Renaming over it then fails with
    # WinError 32 (or 5); waiting a little and trying again almost always succeeds.
    SAVE_RETRY_DELAYS = (0.05, 0.1, 0.15, 0.2, 0.25, 0.3)

    def save(self, _sleep=time.sleep):
        """Write atomically (temp file + rename), retrying briefly if the file is
        locked by another program. Raises OSError if it is still locked after ~1 s."""
        tmp = self.path + ".tmp"
        # v0.24.4: one compact line, written in one go. json.dumps without indent uses
        # Python's fast C writer (json.dump with indent does not): about half the size, faster.
        text = json.dumps(self.to_dict(), separators=(",", ":"), ensure_ascii=False)
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        for delay in self.SAVE_RETRY_DELAYS + (None,):
            try:
                os.replace(tmp, self.path)
                return
            except PermissionError:     # WinError 32 / 5: someone has the file open
                if delay is None:
                    raise
                _sleep(delay)

    def ensure_special(self):
        ids = {c["id"] for c in self.chapters}
        if INBOX not in ids:
            self.chapters.insert(0, {"id": INBOX, "name": "Inbox", "special": True})
        if LOOSE not in ids:
            self.chapters.append({"id": LOOSE, "name": "Loose quests", "special": True})

    def make_sample(self):
        self.categories = default_categories()
        self.chapters = [{"id": INBOX, "name": "Inbox", "special": True},
                         {"id": "start", "name": "Getting started", "special": False},
                         {"id": LOOSE, "name": "Loose quests", "special": True}]
        self.quests = {}
        a = self.add_quest("start", "Right-click me", 0, 120)
        b = self.add_quest("start", "Add a next quest", 200, 40, [a])
        c = self.add_quest("start", "Try inserting between", 200, 200, [a])
        d = self.add_quest("start", "Finish the tour", 400, 120, [b, c])
        self.add_quest("start", "Optional: add a side quest", 200, 320, [c], kind="side")
        self.quests[a]["desc"] = "Right-click any quest to add next quests, sub-quests or side quests."
        self.quests[a]["subtasks"] = [new_task("Open the right-click menu")]
        self.quests[d]["desc"] = "Complete the quests on the left to unlock this one."

    # ---- queries
    def user_chapters_in_order(self):
        order = [c for c in self.chapters if c["id"] == INBOX]
        order += [c for c in self.chapters if not c.get("special")]
        order += [c for c in self.chapters if c["id"] == LOOSE]
        return order

    def chapter(self, cid):
        for c in self.chapters:
            if c["id"] == cid:
                return c
        return None

    def chapter_quests(self, cid):
        return [q for q in self.quests.values() if q["chapter"] == cid]

    def progress(self, cid):
        """(done, total) of a chapter; cancelled quests are left out of both."""
        qs = [q for q in self.chapter_quests(cid) if not q["cancelled"]]
        return sum(1 for q in qs if q["done"]), len(qs)

    def overall_progress(self):
        """(done, total) over every chapter except the Inbox."""
        done = total = 0
        for c in self.chapters:
            if c["id"] != INBOX:
                d, n = self.progress(c["id"])
                done, total = done + d, total + n
        return done, total

    def cat_color(self, name):
        for c in self.categories:
            if c["name"] == name:
                return c["color"]
        return None

    def status(self, qid, _seen=None):
        q = self.quests[qid]
        if q["done"]:
            return "done"
        if q["cancelled"]:
            return "cancelled"
        seen = (_seen or set()) | {qid}
        if q["kind"] == "side":
            parent = self.quests.get(q["deps"][0]) if q["deps"] else None
            if parent is None:
                return "available"
            if parent["id"] in seen:
                return "locked"
            return "locked" if self.status(parent["id"], seen) == "locked" else "available"
        for d in q["deps"]:
            dq = self.quests.get(d)
            if dq and dq["kind"] != "side" and not closed(dq):     # cancelled ones unlock too
                return "locked"
        return "available"

    def depends_on(self, a, b, _seen=None):
        """True if quest a depends (directly or not) on quest b."""
        seen = _seen if _seen is not None else set()
        for d in self.quests[a]["deps"]:
            if d == b:
                return True
            if d in self.quests and d not in seen:
                seen.add(d)
                if self.depends_on(d, b, seen):
                    return True
        return False

    def dependents(self, qid):
        return [q["id"] for q in self.quests.values() if qid in q["deps"]]

    # ---- "waits for" links (any chapter)
    def waits_for(self, qid):
        """The quests this main quest waits for (in any chapter), in link order."""
        q = self.quests.get(qid)
        if q is None or q["kind"] == "side":
            return []
        return [d for d in q["deps"] if d in self.quests and self.quests[d]["kind"] != "side"]

    def blocks(self, qid):
        """Main quests (in any chapter) that wait for this one."""
        if qid not in self.quests or self.quests[qid]["kind"] == "side":
            return []
        return [q["id"] for q in self.quests.values()
                if q["kind"] == "main" and qid in q["deps"]]

    def blocks_map(self):
        """{quest id: [main quests that wait for it]} for every quest, in one pass. Use it when
        many quests need blocks() at once (drawing a chapter), instead of one scan per quest."""
        out = {}
        for q in self.quests.values():
            if q["kind"] != "main":
                continue
            for d in q["deps"]:
                dq = self.quests.get(d)
                if dq is not None and dq["kind"] == "main":
                    out.setdefault(d, []).append(q["id"])
        return out

    def outside_links(self, qid, blocks_map=None):
        """(waits_for, blocks) limited to quests in other chapters than qid's.
        `blocks_map` (from blocks_map()) saves scanning every quest."""
        cid = self.quests[qid]["chapter"]
        if blocks_map is None:
            blocks = self.blocks(qid)
        elif self.quests[qid]["kind"] == "main":
            blocks = blocks_map.get(qid, [])
        else:
            blocks = []                         # side quests block nothing
        return ([d for d in self.waits_for(qid) if self.quests[d]["chapter"] != cid],
                [b for b in blocks if self.quests[b]["chapter"] != cid])

    def can_wait(self, qid, dep):
        """May main quest qid wait for main quest dep (any chapter, no loops)?"""
        return (qid in self.quests and dep in self.quests
                and self.quests[qid]["kind"] == "main" and self.quests[dep]["kind"] == "main"
                and self.can_link(qid, dep))

    def link_many(self, ids, deps):
        """Every quest in ids waits for every quest in deps, where allowed.
        Returns how many links were added."""
        n = 0
        for qid in ids:
            for dep in deps:
                if self.can_wait(qid, dep):
                    self.quests[qid]["deps"].append(dep)
                    n += 1
        return n

    def chapter_name(self, qid):
        c = self.chapter(self.quests[qid]["chapter"])
        return c["name"] if c else ""

    def descendants(self, qid):
        out, stack = set(), [qid]
        while stack:
            for c in self.dependents(stack.pop()):
                if c not in out:
                    out.add(c)
                    stack.append(c)
        return out

    def side_tree(self, qid):
        """Side quests hanging under qid, directly or under its side quests (not through main quests)."""
        out, stack = set(), [qid]
        while stack:
            for c in self.dependents(stack.pop()):
                if self.quests[c]["kind"] == "side" and c not in out:
                    out.add(c)
                    stack.append(c)
        return out

    def free_spot(self, cid, x, y, ignore=()):
        qs = [q for q in self.chapter_quests(cid) if q["id"] not in ignore]
        for _ in range(300):
            if not any(abs(q["x"] - x) < NODE_W + 20 and abs(q["y"] - y) < NODE_H + 20 for q in qs):
                break
            y += NODE_H + 30
        return x, y

    def next_free_row(self, cid):
        qs = self.chapter_quests(cid)
        return (max(q["y"] for q in qs) + NODE_H + 30) if qs else 0

    # ---- changes
    def add_quest(self, cid, title, x, y, deps=None, kind="main", category=""):
        x, y = self.free_spot(cid, x, y)
        qid = new_id()
        while qid in self.quests:
            qid = new_id()
        q = json.loads(json.dumps(QUEST_DEFAULTS))
        q.update({"id": qid, "chapter": cid, "title": title, "kind": kind, "x": x, "y": y,
                  "deps": list(deps or []), "category": category, "created": now_iso()})
        self.quests[qid] = q
        return qid

    def add_category(self, name):
        for c in self.categories:
            if c["name"].lower() == name.lower():
                return c["name"]
        color = EXTRA_COLORS[len(self.categories) % len(EXTRA_COLORS)]
        self.categories.append({"name": name, "color": color})
        return name

    def add_to_inbox(self, title):
        """The Inbox receives quests from your team (v0.23.1); your own ideas go to Loose."""
        n = len(self.chapter_quests(INBOX))
        return self.add_quest(INBOX, title, (n % 4) * 190, (n // 4) * 100)

    def add_to_loose(self, title):
        """Quick add (Ctrl+N, the mini window): your own idea, in Loose quests (v0.23.1)."""
        n = len(self.chapter_quests(LOOSE))
        return self.add_quest(LOOSE, title, (n % 4) * 190, (n // 4) * 100)

    # ---- team (v0.23.1): quests sent to / received from a teammate
    def by_team_id(self, team_id, sent=None):
        """The quest with this team id (sent=True: my sent one, False: one I received)."""
        if not team_id:
            return None
        for qid, q in self.quests.items():
            if q["team_id"] == team_id and (sent is None or bool(q["sent_to"]) == sent):
                return qid
        return None

    def receive_quest(self, msg):
        """A quest from a teammate arrives in the Inbox, waiting for an answer. Sent again
        (same team id, still unanswered): the copy is updated, never doubled. Returns
        (quest id, "new" / "updated" / "old")."""
        tid, data = msg["team_id"], msg["quest"]
        qid = self.by_team_id(tid, sent=False)
        if qid is not None and not self.quests[qid]["incoming"]:
            return qid, "old"               # answered already: a late copy changes nothing
        how = "updated"
        if qid is None:
            qid, how = self.add_to_inbox(data["title"]), "new"
        q = self.quests[qid]
        cat = data.get("category", "")
        if cat:
            cat = self.add_category(cat)
        q.update({"title": data["title"], "desc": data.get("desc", ""), "category": cat,
                  "due": data.get("due", ""), "due_time": data.get("due_time", ""),
                  "importance": data.get("importance", DEFAULT_IMPORTANCE),
                  "subtasks": [new_task(t["text"], t.get("done", False))
                               for t in data.get("tasks", [])],
                  "team_id": tid, "from_name": msg["from"], "incoming": True,
                  "done": False, "done_at": "", "cancelled": "", "cancel_note": ""})
        dw = data.get("done_when", "")             # v0.24.3 (older senders send none)
        q["done_when"] = dw if isinstance(dw, str) else ""
        q["done_when_on"] = bool(q["done_when"])
        q["result"] = ""
        if parse_date(q["due"]) is None:
            q["due"] = ""
        if not q["due"] or parse_time(q["due_time"]) is None:
            q["due_time"] = ""
        if not isinstance(q["importance"], int) or not 0 <= q["importance"] < len(IMPORTANCE):
            q["importance"] = DEFAULT_IMPORTANCE
        return qid, how

    def accept(self, qid):
        self.quests[qid]["incoming"] = False

    def mark_sent(self, qid, to, team_id, when=None):
        q = self.quests[qid]
        q.update({"team_id": team_id, "sent_to": to, "sent_state": "waiting",
                  "sent_at": when or now_iso()})

    def apply_answer(self, msg):
        """An answer from the person I sent a quest to. "done" ticks my copy too; "cancelled"
        only tells me. Returns my quest id, or None if I no longer have it (or it came from
        someone else)."""
        qid = self.by_team_id(msg["team_id"], sent=True)
        if qid is None or self.quests[qid]["sent_to"] != msg["from"]:
            return None
        q = self.quests[qid]
        if msg["state"] == "accepted" and q["sent_state"] in ("done", "cancelled", "declined",
                                                          "returned"):
            return None                     # a late "accepted" never undoes a final answer
        q["sent_state"] = msg["state"]
        res = msg.get("result", "")                 # v0.24.3: their Result comes back
        if msg["state"] == "done" and isinstance(res, str) and res.strip():
            q["result"] = res.strip()
            q["done_when_on"] = True
        if msg["state"] == "done" and not closed(q):
            self.set_done(qid, True)
        return qid

    def needs_result(self, qid):
        """v0.24.3: it says what finishing it needs, but its Result is still empty."""
        q = self.quests[qid]
        return bool(q["done_when"].strip()) and not q["result"].strip()

    def add_note_line(self, qid, line):
        """v0.23.7: a team note goes at the bottom of the quest's own notes."""
        q = self.quests[qid]
        desc = q["desc"].rstrip()
        q["desc"] = desc + ("\n" if desc else "") + line

    def add_next(self, src, title):
        s = self.quests[src]
        return self.add_quest(s["chapter"], title, s["x"] + 190, s["y"], [src], category=s["category"])

    def held_by(self, qid):
        """Locked only by quests sent to teammates: their names, in order (else [])."""
        q = self.quests[qid]
        if q["kind"] == "side" or closed(q):
            return []
        names, other = [], False
        for d in q["deps"]:
            dq = self.quests.get(d)
            if dq is None or dq["kind"] == "side" or closed(dq):
                continue
            if sent_away(dq):
                if dq["sent_to"] not in names:
                    names.append(dq["sent_to"])
            else:
                other = True
        return [] if other else names

    def add_required(self, target, title):
        t = self.quests[target]
        new = self.add_quest(t["chapter"], title, t["x"] - 190, t["y"], category=t["category"])
        t["deps"].append(new)
        return new

    def add_side(self, parent, title):
        p = self.quests[parent]
        return self.add_quest(p["chapter"], title, p["x"], p["y"] + NODE_H + 36, [parent],
                              kind="side", category=p["category"])

    def insert_between(self, a, b, title):
        A, B = self.quests[a], self.quests[b]
        gap = B["x"] - A["x"]
        need = 2 * (NODE_W + 40)
        if gap < need:                      # make room: push B and everything after it to the right
            shift = need - gap
            for qid in {b} | self.descendants(b):
                if self.quests[qid]["chapter"] == B["chapter"]:
                    self.quests[qid]["x"] += shift
        new = self.add_quest(A["chapter"], title, (A["x"] + B["x"]) / 2, (A["y"] + B["y"]) / 2, [a],
                             category=A["category"])
        B["deps"] = [new if d == a else d for d in B["deps"]]
        return new

    def can_link(self, qid, dep):
        """May qid be made to depend on dep without creating a loop?"""
        return (qid != dep and qid in self.quests and dep in self.quests
                and dep not in self.quests[qid]["deps"] and not self.depends_on(dep, qid))

    def link(self, qid, dep):
        if not self.can_link(qid, dep):
            return False
        self.quests[qid]["deps"].append(dep)
        return True

    def unlink(self, dep, qid):
        q = self.quests[qid]
        q["deps"] = [d for d in q["deps"] if d != dep]

    # ---- side-quest links and drag-to-connect
    def can_make_side(self, child, parent):
        """May child hang under parent as a side quest?"""
        if child == parent or child not in self.quests or parent not in self.quests:
            return False
        c, p = self.quests[child], self.quests[parent]
        if c["chapter"] != p["chapter"]:
            return False
        if c["kind"] == "side" and c["deps"] == [parent]:
            return False                        # already there
        return parent not in self.side_tree(child)     # no loops of side quests

    def make_side(self, child, parent):
        """Turn child into a side quest of parent. Its own main links are dropped
        (a side quest has exactly one parent and never blocks anything)."""
        if not self.can_make_side(child, parent):
            return False
        for q in self.quests.values():
            if q["kind"] == "main" and child in q["deps"]:
                q["deps"] = [d for d in q["deps"] if d != child]
        c = self.quests[child]
        c["kind"], c["deps"] = "side", [parent]
        return True

    def detach_side(self, qid):
        """Turn a side quest back into an unlinked main quest (its own side quests stay)."""
        q = self.quests[qid]
        q["kind"], q["deps"] = "main", []

    def ports(self, qid):
        return MAIN_PORTS if self.quests[qid]["kind"] == "main" else SIDE_PORTS

    def resolve_connection(self, a, port_a, b, port_b):
        """What dragging a line from a's port_a onto b's port_b would do.
        Returns ("main" | "side", child, parent) or None if not allowed."""
        if a == b or a not in self.quests or b not in self.quests:
            return None
        if PORT_MATCH.get(port_a) != port_b:
            return None
        if port_a not in self.ports(a) or port_b not in self.ports(b):
            return None
        if port_a in ("right", "left"):
            child, parent = (b, a) if port_a == "right" else (a, b)
            if self.quests[child]["chapter"] != self.quests[parent]["chapter"]:
                return None
            return ("main", child, parent) if self.can_link(child, parent) else None
        child, parent = (b, a) if port_a == "bottom" else (a, b)
        return ("side", child, parent) if self.can_make_side(child, parent) else None

    def connect(self, a, port_a, b, port_b):
        """Apply a drag-to-connect. Returns the resolve_connection result, or None."""
        r = self.resolve_connection(a, port_a, b, port_b)
        if r is None:
            return None
        kind, child, parent = r
        if kind == "main":
            self.link(child, parent)
        else:
            self.make_side(child, parent)
        return r

    # ---- deadlines and importance
    def set_due(self, qid, date_str, time_str=""):
        """Set or clear ('' ) a deadline. Invalid values raise ValueError."""
        q = self.quests[qid]
        if not date_str:
            q["due"], q["due_time"] = "", ""
            return
        if parse_date(date_str) is None:
            raise ValueError("bad date: %r" % date_str)
        if time_str and parse_time(time_str) is None:
            raise ValueError("bad time: %r" % time_str)
        q["due"], q["due_time"] = date_str, time_str or ""

    def set_importance(self, qid, level):
        self.quests[qid]["importance"] = min(max(int(level), 0), len(IMPORTANCE) - 1)

    def set_jira(self, qid, flag):
        self.quests[qid]["jira"] = bool(flag)

    def set_milestone(self, qid, flag):
        self.quests[qid]["milestone"] = bool(flag)

    def set_jira_url(self, qid, url):
        """Set or clear ('') the Jira link. A bad address raises ValueError.
        Setting a link also marks the quest as a Jira task."""
        url = (url or "").strip()
        if url and not valid_url(url):
            raise ValueError("not a web address: %r" % url)
        q = self.quests[qid]
        q["jira_url"] = url
        if url:
            q["jira"] = True

    def days_left(self, qid, now=None):
        """Whole days until the deadline (negative = late), or None without one."""
        d = parse_date(self.quests[qid]["due"])
        if d is None:
            return None
        now = now or datetime.datetime.now()
        return (d - now.date()).days

    def due_state(self, qid, now=None):
        """'none' (no deadline, done or cancelled) | 'overdue' | 'today' | 'soon' | 'later'."""
        q = self.quests[qid]
        if closed(q):
            return "none"
        now = now or datetime.datetime.now()
        delta = self.days_left(qid, now)
        if delta is None:
            return "none"
        if delta < 0:
            return "overdue"
        if delta == 0:
            t = parse_time(q["due_time"])
            return "overdue" if t is not None and now.time() > t else "today"
        return "soon" if delta <= DUE_SOON_DAYS else "later"

    def due_label(self, qid, now=None):
        """Short text for the badge on the card ('' without a deadline)."""
        q = self.quests[qid]
        d = parse_date(q["due"])
        if d is None:
            return ""
        now = now or datetime.datetime.now()
        delta = (d - now.date()).days
        if not closed(q) and delta < 0:
            return "%d day%s late" % (-delta, "" if delta == -1 else "s")
        text = nice_date(d, now.date())
        if q["due_time"]:
            text += " " + q["due_time"]
        return text

    def due_long(self, qid, now=None):
        """Longer text for the detail panel / tooltip."""
        q = self.quests[qid]
        d = parse_date(q["due"])
        if d is None:
            return "No deadline"
        now = now or datetime.datetime.now()
        when = "%s %d %s %d" % (DAY_ABBR[d.weekday()], d.day, MONTH_ABBR[d.month - 1], d.year)
        if q["due_time"]:
            when += ", " + q["due_time"]
        if closed(q):
            return "Due " + when
        state, delta = self.due_state(qid, now), (d - now.date()).days
        if state == "overdue":
            rest = "late" if delta == 0 else "%d day%s late" % (-delta, "" if delta == -1 else "s")
        elif delta == 0:
            rest = "today"
        elif delta == 1:
            rest = "tomorrow"
        else:
            rest = "in %d days" % delta
        return "Due %s  (%s)" % (when, rest)

    def at_risk(self, qid, now=None):
        """Locked by unfinished requirements while the deadline is close or passed."""
        return (self.status(qid) == "locked"
                and self.due_state(qid, now) in ("overdue", "today", "soon"))

    def urgency_key(self, qid, now=None):
        """Sort key: overdue first, then by deadline, then importance, then title."""
        q = self.quests[qid]
        order = {"overdue": 0, "today": 1, "soon": 2, "later": 3, "none": 4}
        d = parse_date(q["due"]) or datetime.date.max
        t = parse_time(q["due_time"]) or datetime.time.max
        return (order[self.due_state(qid, now)], d, t, -q["importance"], q["title"].lower())

    def next_quests(self, now=None):
        """What to do next, for the mini window: every quest that is not done and not
        locked (all chapters, Inbox included), most urgent first."""
        ids = [qid for qid, q in self.quests.items()
               if not closed(q) and not q["incoming"] and self.status(qid) != "locked"]
        return sorted(ids, key=lambda qid: self.urgency_key(qid, now))

    def done_today(self, now=None):
        """Quests completed today (by their done_at time), newest first."""
        now = now or datetime.datetime.now()
        out = []
        for qid, q in self.quests.items():
            if not q["done"] or not q["done_at"]:
                continue
            try:
                t = datetime.datetime.fromisoformat(q["done_at"])
            except ValueError:
                continue
            if t.date() == now.date():
                out.append((t, qid))
        out.sort(reverse=True)
        return [qid for _, qid in out]

    # ---- daily focus (Phase 11)
    def roll_day(self, today):
        """Start a new day's focus list if the saved one is from an earlier day. Its unfinished
        quests become `carry` (pre-ticked next morning); if nothing was picked that day, the
        older carry is kept. Returns True when the day changed. Only rolls forward: if the
        clock goes back, today's list is kept."""
        f, day = self.focus, today.isoformat()
        if f["date"] >= day:
            return False
        open_ = lambda ids: [q for q in ids if q in self.quests and not closed(self.quests[q])]
        carry = open_(f["ids"]) if f["ids"] else open_(f["carry"])
        self.focus = {"date": day, "ids": [], "arrived": "", "carry": carry}
        return True

    def focus_ids(self):
        return [q for q in self.focus["ids"] if q in self.quests]

    def focus_progress(self):
        ids = self.focus_ids()
        return sum(1 for q in ids if self.quests[q]["done"]), len(ids)

    def set_focus(self, ids, arrived=None):
        out = []
        for q in ids:
            if q in self.quests and q not in out:
                out.append(q)
        self.focus["ids"] = out
        if arrived is not None:
            self.set_arrived(arrived)

    def set_arrived(self, hhmm):
        if hhmm and parse_time(hhmm) is None:
            raise ValueError("not a time: %r" % hhmm)
        self.focus["arrived"] = hhmm or ""

    def add_to_focus(self, qid):
        if qid in self.quests and qid not in self.focus["ids"]:
            self.focus["ids"].append(qid)

    def tell(self, kind, value):
        """Let the window know something happened ("done": a quest id, "cancelled": a list of
        ids, "deleted": how many). The easter eggs (v0.22) and the team (v0.23.1) listen."""
        for fn in self.listeners:
            fn(kind, value)

    def set_done(self, qid, done):
        q = self.quests[qid]
        if done and not q["done"]:
            self.tell("done", qid)
        q["done"] = bool(done)
        q["done_at"] = now_iso() if done else ""
        if done:
            q["cancelled"] = q["cancel_note"] = ""

    # ---- cancel (Phase 16)
    def cancel_quests(self, ids, note="", when=None):
        """Cancel these open quests and their side quests: kept, but out of the way (they
        don't block, aren't counted, never overdue; the reminder is switched off and they
        leave today's focus list). Returns the ids that were cancelled."""
        when = when or now_iso()
        note = " ".join((note or "").split())
        out = []
        for qid in ids:
            if qid not in self.quests:
                continue
            for c in [qid] + sorted(self.side_tree(qid)):
                q = self.quests[c]
                if closed(q) or c in out:
                    continue
                q["cancelled"], q["cancel_note"], q["remind_at"] = when, note, ""
                out.append(c)
        self.focus["ids"] = [q for q in self.focus["ids"] if q not in out]
        if out:
            self.tell("cancelled", out)
        return out

    def restore_quests(self, ids):
        """Bring cancelled quests (and their cancelled side quests) back as open quests."""
        out = []
        for qid in ids:
            if qid not in self.quests:
                continue
            for c in [qid] + sorted(self.side_tree(qid)):
                q = self.quests[c]
                if q["cancelled"] and c not in out:
                    q["cancelled"] = q["cancel_note"] = ""
                    out.append(c)
        return out

    def delete_quest(self, qid, quiet=False):
        """quiet: not counted as a deletion (a declined team quest, v0.23.1)."""
        if qid not in self.quests:
            return
        for c in [c for c in self.dependents(qid) if self.quests[c]["kind"] == "side"]:
            self.delete_quest(c, quiet)
        q = self.quests[qid]
        for other in self.quests.values():
            if qid in other["deps"]:     # reconnect the chain around the deleted quest
                other["deps"] = [d for d in other["deps"] if d != qid]
                if q["kind"] != "side":
                    other["deps"] += [d for d in q["deps"] if d not in other["deps"] and d != other["id"]]
        del self.quests[qid]
        if not quiet:
            self.tell("deleted", 1)

    def copy_quests(self, ids):
        """Deep copies of these quests, for the clipboard (unknown ids are skipped)."""
        return [json.loads(json.dumps(self.quests[i])) for i in ids if i in self.quests]

    def paste_quests(self, cid, items, x, y):
        """Insert copies of `items` (from copy_quests) into chapter cid, their top-left card at
        (x, y) and the rest keeping their layout. Links between pasted quests are kept, links
        to anything else are dropped; a side quest pasted without its parent becomes a main
        quest. Copies start not done, with their tasks unticked. Returns the new ids in order."""
        if not items:
            return []
        x0 = min(q["x"] for q in items)
        y0 = min(q["y"] for q in items)
        ids = {}
        for q in items:
            nid = new_id()
            while nid in self.quests or nid in ids.values():
                nid = new_id()
            ids[q["id"]] = nid
        cats = {c["name"] for c in self.categories}
        out = []
        for src in items:
            q = json.loads(json.dumps(QUEST_DEFAULTS))
            q.update(json.loads(json.dumps(src)))
            deps = [ids[d] for d in src["deps"] if d in ids]
            if src["kind"] == "side" and not (src["deps"] and src["deps"][0] in ids):
                q["kind"], deps = "main", []
            if q["category"] and q["category"] not in cats:
                q["category"] = self.add_category(q["category"])
                cats.add(q["category"])
            q.update({"id": ids[src["id"]], "chapter": cid, "deps": deps,
                      "x": int(x + src["x"] - x0), "y": int(y + src["y"] - y0),
                      "done": False, "done_at": "", "created": now_iso(),
                      "cancelled": "", "cancel_note": "",
                      "team_id": "", "from_name": "", "incoming": False,    # a copy is yours
                      "sent_to": "", "sent_state": "", "sent_at": "",
                      "subtasks": [new_task(s["text"]) for s in src["subtasks"]]})
            self.quests[q["id"]] = q
            out.append(q["id"])
        return out

    def complete_many(self, ids):
        """Complete these quests, in dependency order, so finishing one can unlock the next
        within the same group. Returns the ids that stayed locked."""
        todo = [i for i in ids if i in self.quests and not closed(self.quests[i])]
        progress = True
        while todo and progress:
            progress = False
            for qid in list(todo):
                if self.status(qid) != "locked":
                    self.set_done(qid, True)
                    todo.remove(qid)
                    progress = True
        return todo

    def move_many(self, ids, cid):
        """Move several quests (with their side quests) to chapter cid as one group: their
        layout and all their "waits for" links are kept (links work across chapters). A side
        quest whose parent stays behind becomes a main quest."""
        moved = set()
        for qid in ids:
            if qid in self.quests:
                moved |= {qid} | self.side_tree(qid)
        if not moved:
            return
        for m in moved:
            q = self.quests[m]
            if q["kind"] == "side" and not (q["deps"] and q["deps"][0] in moved):
                q["kind"], q["deps"] = "main", []
        x0 = min(self.quests[m]["x"] for m in moved)
        y0 = min(self.quests[m]["y"] for m in moved)
        x, y = self.free_spot(cid, 0, self.next_free_row(cid), ignore=moved)
        for m in moved:
            q = self.quests[m]
            q["x"], q["y"] = x + (q["x"] - x0), y + (q["y"] - y0)
            q["chapter"] = cid

    def move_to_chapter(self, qid, cid):
        q = self.quests[qid]
        moved = {qid} | self.side_tree(qid)
        dx0, dy0 = q["x"], q["y"]
        if q["kind"] == "side":                 # leaves its parent: becomes a main quest
            q["deps"], q["kind"] = [], "main"
        x, y = self.free_spot(cid, 0, self.next_free_row(cid))
        for m in moved:
            mq = self.quests[m]
            mq["x"], mq["y"] = x + (mq["x"] - dx0), y + (mq["y"] - dy0)
            mq["chapter"] = cid

    def add_chapter(self, name):
        cid = new_id()
        idx = max(i for i, c in enumerate(self.chapters) if not c.get("special") or c["id"] == INBOX) + 1
        self.chapters.insert(idx, {"id": cid, "name": name, "special": False})
        return cid

    def move_chapter(self, cid, to):
        """Put a user chapter at position `to` among the user chapters (0 = first, right
        under the Inbox). Inbox and Loose quests never move. Returns True if it moved."""
        users = [c for c in self.chapters if not c.get("special")]
        ch = self.chapter(cid)
        if ch is None or ch.get("special"):
            return False
        frm = users.index(ch)
        to = min(max(int(to), 0), len(users) - 1)
        if to == frm:
            return False
        users.insert(to, users.pop(frm))
        it = iter(users)                    # specials keep their slots in the list
        self.chapters = [c if c.get("special") else next(it) for c in self.chapters]
        return True

    def rename_chapter(self, cid, name):
        ch = self.chapter(cid)
        name = " ".join((name or "").split())
        if ch is None or ch.get("special") or not name or name == ch["name"]:
            return False
        ch["name"] = name
        return True

    @staticmethod
    def move_task(q, frm, to):
        """Move task number frm to position to in quest q. Returns True if it moved."""
        subs = q["subtasks"]
        if not (0 <= frm < len(subs)) or not (0 <= to < len(subs)) or frm == to:
            return False
        subs.insert(to, subs.pop(frm))
        return True

    def add_template(self, tpl, name=None, today=None):
        """Insert a ready-made questline (see templates.py) as a new chapter. Returns its id."""
        from .templates import COL_W, ROW_H, SIDE_DY
        today = today or datetime.date.today()
        cid = self.add_chapter(name or tpl["name"])
        ids, pos = {}, {}
        for t in tpl["quests"]:            # listed in dependency order
            if "side_of" in t:
                px, py = pos[t["side_of"]]
                x, y, deps, kind = px, py + SIDE_DY, [ids[t["side_of"]]], "side"
            else:
                x, y = int(t["col"] * COL_W), int(t["row"] * ROW_H)
                deps, kind = [ids[k] for k in t.get("deps", [])], "main"
            cat = t.get("category", "")
            if cat:
                cat = self.add_category(cat)        # re-created if the user deleted it
            # exact placement: templates are laid out on a grid that never overlaps
            qid = new_id()
            while qid in self.quests:
                qid = new_id()
            q = json.loads(json.dumps(QUEST_DEFAULTS))
            q.update({"id": qid, "chapter": cid, "title": t["title"], "kind": kind, "x": x, "y": y,
                      "deps": deps, "category": cat, "created": now_iso(),
                      "desc": t.get("desc", ""), "importance": t.get("importance", DEFAULT_IMPORTANCE),
                      "subtasks": [new_task(s) for s in t.get("tasks", [])]})
            if "due_in" in t:
                q["due"] = (today + datetime.timedelta(days=t["due_in"])).isoformat()
            if t.get("waiting_on"):
                q["waiting"], q["waiting_on"] = True, t["waiting_on"]
            self.quests[qid] = q
            ids[t["key"]], pos[t["key"]] = qid, (x, y)
        return cid

    def delete_chapter(self, cid):
        gone = {q["id"] for q in self.chapter_quests(cid)}
        for qid in gone:
            del self.quests[qid]
        if gone:
            self.tell("deleted", len(gone))
        for q in self.quests.values():      # links from other chapters into the deleted one
            q["deps"] = [d for d in q["deps"] if d not in gone]
        self.chapters = [c for c in self.chapters if c["id"] != cid]


class History:
    """Undo/redo over whole-state snapshots (JSON strings).

    Every step is a full copy of the data, so with a lot of quests 100 steps can use hundreds
    of MB. The oldest steps are dropped once they use more than max_mb (but the newest
    min_steps are always kept)."""

    def __init__(self, snapshot, limit=UNDO_LIMIT, merge_seconds=UNDO_MERGE_SECONDS,
                 max_mb=UNDO_MAX_MB, min_steps=UNDO_MIN_STEPS):
        self.current = snapshot
        self.undo_stack, self.redo_stack = [], []
        self.limit, self.merge_seconds = limit, merge_seconds
        self.max_chars, self.min_steps = int(max_mb * 1024 * 1024), min_steps
        self.last_key, self.last_time = None, 0.0

    def commit(self, snapshot, key=None, now=None):
        """Record a new state. Same-key changes close together merge into one step.
        Returns False if nothing changed."""
        if snapshot == self.current:
            return False
        now = time.monotonic() if now is None else now
        merge = key is not None and key == self.last_key and now - self.last_time < self.merge_seconds
        if not merge:
            self.undo_stack.append(self.current)
            del self.undo_stack[:-self.limit]
            self.trim()
        self.redo_stack.clear()
        self.current, self.last_key, self.last_time = snapshot, key, now
        return True

    def trim(self):
        total = sum(len(x) for x in self.undo_stack)
        while len(self.undo_stack) > self.min_steps and total > self.max_chars:
            total -= len(self.undo_stack.pop(0))

    def can_undo(self):
        return bool(self.undo_stack)

    def can_redo(self):
        return bool(self.redo_stack)

    def undo(self):
        if not self.undo_stack:
            return None
        self.redo_stack.append(self.current)
        self.current, self.last_key = self.undo_stack.pop(), None
        return self.current

    def redo(self):
        if not self.redo_stack:
            return None
        self.undo_stack.append(self.current)
        self.current, self.last_key = self.redo_stack.pop(), None
        return self.current
