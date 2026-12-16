"""Team (v0.23): the shared team folder, profiles and the join log. No Qt.

Everything here touches the network folder, so it only runs in the background helper
(team_link.py), never in the window's own work: a slow or unreachable folder must never make
a click wait. Every function takes the folder path and raises OSError when it can't reach it.

The shared folder looks like this:

    Questline\\
      team_log.txt          one line per join, kept
      people\\
        Berk\\
          profile.txt       name, joined, PC name, version, last seen
          inbox\\            this person's mailbox: one small .json file per message
          overview.json     what they share with the team (v0.23.4, see overview.py)

Messages (v0.23.1) are written as "<name>.tmp" and then renamed, so a half-written file is never
read. The receiver deletes them once they are safely in its own quests.json.
    quest:  a quest sent to someone (title, notes, tasks, deadline, importance, category)
    answer: what became of it - "accepted", "declined" (with a note), "done", "cancelled",
            "returned" ("Send back...", with a note, v0.23.7)
    withdraw: the sender took it back ("Cancel sending", v0.23.2)
    note:   a note about a quest both have ("Ask for help...", "Reply...", v0.23.7)
    team:   a one-line message to everyone (v0.23.8); in the outbox its "to" is EVERYONE
"""
import datetime
import getpass
import json
import os
import re
import socket
import uuid

LOG_FILE = "team_log.txt"
PEOPLE = "people"
PROFILE = "profile.txt"
INBOX = "inbox"
OVERVIEW = "overview.json"
STAMP = "%Y-%m-%d %H:%M"
NAME_MAX = 40
ACTIVE_MIN = 15             # "active now": seen in the last 15 minutes (it writes every 10)
MAIL_EVERY_S = 30           # the mailbox is looked at every 30 s
SEEN_EVERY_S = 10 * 60      # "last seen" is written every 10 minutes

# Characters Windows doesn't allow in folder names, and names it keeps for itself.
_BAD = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_RESERVED = {"CON", "PRN", "AUX", "NUL"} | {"COM%d" % i for i in range(1, 10)} \
    | {"LPT%d" % i for i in range(1, 10)}


def clean_name(text):
    """A name that also works as a folder name ("" when nothing usable is left)."""
    s = _BAD.sub("", text or "")
    s = " ".join(s.split())[:NAME_MAX].rstrip(" .")
    if s.upper() in _RESERVED:
        s = ""
    return s


def pc_name():
    return os.environ.get("COMPUTERNAME") or socket.gethostname() or "this PC"


def windows_user():
    try:
        return getpass.getuser()
    except Exception:           # no user name in the environment: leave the box empty
        return ""


def stamp(now):
    return now.strftime(STAMP)


def parse_stamp(text):
    try:
        return datetime.datetime.strptime(text.strip(), STAMP)
    except (AttributeError, ValueError):
        return None


def person_dir(root, name):
    return os.path.join(root, PEOPLE, name)


# ---- profile.txt: "key: value" lines, easy to read in Notepad
FIELDS = (("name", "Name"), ("joined", "Joined"), ("pc", "PC"), ("version", "Questline"),
          ("last_seen", "Last seen"))


def read_profile(path):
    """The profile as a dict (missing keys are ""); None if there is no profile file."""
    try:
        with open(path, "r", encoding="utf-8") as f:
            lines = f.read().splitlines()
    except FileNotFoundError:
        return None
    by_label = {label.lower(): key for key, label in FIELDS}
    out = {key: "" for key, _label in FIELDS}
    for line in lines:
        label, sep, value = line.partition(":")
        key = by_label.get(label.strip().lower())
        if sep and key:
            out[key] = value.strip()
    return out


def write_profile(path, prof):
    text = "".join("%s: %s\n" % (label, prof.get(key, "")) for key, label in FIELDS)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(tmp, path)


# ---- what the background helper runs
def check_folder(root):
    """Can we reach the folder and write there? Raises OSError with a plain reason if not."""
    if not root or not root.strip():
        raise OSError("No folder given.")
    if not os.path.isdir(root):
        raise OSError("Questline can't find this folder (or can't reach it right now).")
    test = os.path.join(root, ".questline_write_test_%s.tmp" % os.getpid())
    try:
        with open(test, "w", encoding="utf-8") as f:
            f.write("ok")
        os.remove(test)
    except OSError:
        raise OSError("Questline can reach this folder but can't write there.") from None
    os.makedirs(os.path.join(root, PEOPLE), exist_ok=True)
    return True


def lookup(root, name):
    """Check the folder, then: the profile already using this name, or None."""
    check_folder(root)
    return read_profile(os.path.join(person_dir(root, name), PROFILE))


def join(root, name, pc, version, now):
    """Join as `name` from this PC: the folders, the profile and one log line.
    A name already used on another PC is taken over (the window asked "is this you?" first);
    its first join date is kept."""
    check_folder(root)
    d = person_dir(root, name)
    os.makedirs(os.path.join(d, INBOX), exist_ok=True)
    path = os.path.join(d, PROFILE)
    old = read_profile(path)
    prof = {"name": name, "joined": (old or {}).get("joined") or stamp(now), "pc": pc,
            "version": version, "last_seen": stamp(now)}
    write_profile(path, prof)
    if old is None:
        line = "%s  %s joined (%s)" % (stamp(now), name, pc)
    elif old.get("pc") != pc:
        line = "%s  %s joined again from a new PC (%s, was %s)" % (stamp(now), name, pc,
                                                                    old.get("pc") or "?")
    else:
        line = "%s  %s joined again (%s)" % (stamp(now), name, pc)
    with open(os.path.join(root, LOG_FILE), "a", encoding="utf-8") as f:
        f.write(line + "\n")
    return prof


def touch(root, name, pc, version, now):
    """Write "last seen" (every 10 minutes). Returns "ok", or "moved" when the name has since
    been taken over from another PC (then nothing is written), or "gone" when the profile is
    missing (someone deleted the folder)."""
    path = os.path.join(person_dir(root, name), PROFILE)
    prof = read_profile(path)
    if prof is None:
        if not os.path.isdir(os.path.join(root, PEOPLE)):
            raise OSError("The team folder can't be reached.")
        return "gone"
    if prof.get("pc") and prof["pc"] != pc:
        return "moved"
    prof.update(last_seen=stamp(now), version=version, pc=pc)
    write_profile(path, prof)
    return "ok"


def people(root):
    """Everyone in people\\ (one profile each), sorted by name."""
    base = os.path.join(root, PEOPLE)
    out = []
    for entry in os.listdir(base):
        prof = read_profile(os.path.join(base, entry, PROFILE))
        if prof is None:
            continue
        prof["name"] = prof.get("name") or entry
        out.append(prof)
    out.sort(key=lambda p: p["name"].lower())
    return out


def write_overview(root, name, data):
    """Publish my summary (v0.23.4): written as .tmp, then renamed (never read half-written)."""
    d = person_dir(root, name)
    if not os.path.isdir(d):
        raise OSError("The team folder can't be reached.")
    path = os.path.join(d, OVERVIEW)
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)
    os.replace(path + ".tmp", path)
    return "ok"


def people_overviews(root):
    """people(), each with "overview": their summary, or None (nothing shared, or a bad file)."""
    out = people(root)
    for p in out:
        p["overview"] = None
        path = os.path.join(person_dir(root, p["name"]), OVERVIEW)
        try:
            with open(path, encoding="utf-8") as f:
                p["overview"] = json.load(f)
        except (OSError, ValueError):
            pass
    return out


def mail_count(root, name):
    """How many messages wait in my inbox (one folder listing; empty until v0.23.1)."""
    d = os.path.join(person_dir(root, name), INBOX)
    if not os.path.isdir(d) and os.path.isdir(os.path.join(root, PEOPLE)):
        return 0                # the folder is there, my inbox isn't (yet): nothing waits
    return sum(1 for e in os.listdir(d) if e.endswith(".json"))


# ---- wording
def seen_text(last_seen, now):
    """ "active now", "25 min ago", "today 09:12", "yesterday", "3 days ago", "never"."""
    t = parse_stamp(last_seen) if isinstance(last_seen, str) else last_seen
    if t is None:
        return "never"
    mins = (now - t).total_seconds() / 60
    if mins < ACTIVE_MIN:
        return "active now"
    if mins < 60:
        return "%d min ago" % mins
    days = (now.date() - t.date()).days
    if days <= 0:
        return "today %s" % t.strftime("%H:%M")
    if days == 1:
        return "yesterday"
    return "%d days ago" % days


def joined_text(joined):
    t = parse_stamp(joined)
    return "%d %s %d" % (t.day, t.strftime("%b"), t.year) if t else ""


# ---- messages (v0.23.1)
MSG_VERSION = 1             # newer Questlines can tell what an older one wrote
ANSWERS = ("accepted", "declined", "done", "cancelled", "returned")   # returned: v0.23.7


def new_team_id():
    return uuid.uuid4().hex


def _mid():
    """v0.23.9: every message gets its own id when it is made, so the receiver can skip one
    it already applied (sent twice after a time-out, or read again after a quick restart)."""
    return uuid.uuid4().hex


def quest_message(q, team_id, sender, to, now):
    """What goes to the receiver: the quest's own content, nothing about my map or links."""
    return {"kind": "quest", "v": MSG_VERSION, "team_id": team_id, "from": sender, "to": to,
            "at": stamp(now), "mid": _mid(),
            "quest": {"title": q["title"], "desc": q["desc"], "category": q["category"],
                      "due": q["due"], "due_time": q["due_time"],
                      "importance": q["importance"],
                      "done_when": q.get("done_when", ""),         # v0.24.3
                      "tasks": [{"text": t["text"], "done": bool(t["done"])}
                                for t in q["subtasks"]]}}


def answer_message(team_id, sender, to, state, title, now, note="", result=""):
    """`result`: v0.24.3, the Result box sent back with "done" (several lines allowed)."""
    m = {"kind": "answer", "v": MSG_VERSION, "team_id": team_id, "from": sender, "to": to,
         "at": stamp(now), "mid": _mid(), "state": state, "title": title,
         "note": " ".join((note or "").split())}
    if result and result.strip():
        m["result"] = result.strip()
    return m


def withdraw_message(team_id, sender, to, title, now):
    return {"kind": "withdraw", "v": MSG_VERSION, "team_id": team_id, "from": sender, "to": to,
            "at": stamp(now), "mid": _mid(), "title": title}


def note_message(team_id, sender, to, title, text, now):
    """v0.23.7: a note about a quest both of us have ("which revision?"); the quest stays."""
    return {"kind": "note", "v": MSG_VERSION, "team_id": team_id, "from": sender, "to": to,
            "at": stamp(now), "mid": _mid(), "title": title, "text": " ".join((text or "").split())}


TEAM_MSG_MAX = 200         # characters in a team message (v0.23.8)
EVERYONE = "*"              # outbox "to" of a team message: every person but the sender
                            # ("*" can't be a folder name, so never a person's name)


def team_message(sender, text, now):
    """v0.23.8: one line for the whole team."""
    text = " ".join((text or "").split())[:TEAM_MSG_MAX]
    return {"kind": "team", "v": MSG_VERSION, "team_id": new_team_id(), "from": sender,
            "to": EVERYONE, "at": stamp(now), "mid": _mid(), "text": text}


KINDS = ("quest", "answer", "withdraw", "note", "team")


def valid_message(m):
    if not isinstance(m, dict) or not all(isinstance(m.get(k), str) and m.get(k)
                                          for k in ("kind", "team_id", "from")):
        return False
    if m["kind"] == "quest":
        q = m.get("quest")
        return (isinstance(q, dict) and isinstance(q.get("title"), str)
                and all(isinstance(q.get(k, ""), str)          # v0.23.9: a damaged one never
                        for k in ("desc", "category", "due", "due_time", "done_when"))
                and isinstance(q.get("importance", 1), int)
                and isinstance(q.get("tasks", []), list)
                and all(isinstance(t, dict) and isinstance(t.get("text"), str)
                        for t in q.get("tasks", [])))
    if m["kind"] == "answer":
        return m.get("state") in ANSWERS
    if m["kind"] in ("note", "team"):
        return isinstance(m.get("text"), str) and bool(m["text"].strip())
    return m["kind"] == "withdraw"


def post(root, items):
    """Write messages into people's inboxes. items: [(to, message)]. Returns one result per
    item: "ok", or "nobody" when that person's folder is not there (left the team?).
    Raises OSError if the team folder can't be reached (then nothing is lost: try again)."""
    if not os.path.isdir(os.path.join(root, PEOPLE)):
        raise OSError("The team folder can't be reached.")
    flat, which = [], []                # a team message goes to everyone but its sender
    for i, (to, msg) in enumerate(items):
        if to == EVERYONE:
            for p in sorted(os.listdir(os.path.join(root, PEOPLE))):
                if p != msg["from"] and os.path.isdir(person_dir(root, p)):
                    flat.append((p, msg))
                    which.append(i)
        else:
            flat.append((to, msg))
            which.append(i)
    res = ["ok"] * len(items)
    for i, r in zip(which, _post(root, flat)):
        if r != "ok":
            res[i] = r
    return res


def _post(root, items):
    out = []
    for n, (to, msg) in enumerate(items):
        d = os.path.join(person_dir(root, to), INBOX)
        if not os.path.isdir(person_dir(root, to)):
            out.append("nobody")
            continue
        os.makedirs(d, exist_ok=True)
        # sorts in the order written (microseconds, then the place in this batch)
        name = "%s-%03d_%s_%s" % (datetime.datetime.now().strftime("%Y%m%d-%H%M%S-%f"), n,
                                  msg["kind"], uuid.uuid4().hex[:8])
        tmp = os.path.join(d, name + ".tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(msg, f, ensure_ascii=False)
        os.replace(tmp, os.path.join(d, name + ".json"))
        out.append("ok")
    return out


def take_inbox(root, name, handled=()):
    """Delete the messages already handled, then read what waits (oldest first).
    Returns [(file name, message)]. A file that can't be read as a message is renamed
    "...bad" so it isn't read again every 30 s. Messages of an unknown kind (from a newer
    Questline) are left where they are."""
    d = os.path.join(person_dir(root, name), INBOX)
    if not os.path.isdir(d):
        if os.path.isdir(os.path.join(root, PEOPLE)):
            return []
        raise OSError("The team folder can't be reached.")
    for f in handled:
        try:
            os.remove(os.path.join(d, f))
        except FileNotFoundError:
            pass
    out = []
    for f in sorted(os.listdir(d)):
        if not f.endswith(".json"):
            continue
        path = os.path.join(d, f)
        try:
            with open(path, "r", encoding="utf-8") as fh:
                m = json.load(fh)
        except ValueError:
            m = None
        except OSError:                 # held by another program: try it at the next check
            continue                    # (v0.23.9: before, it stopped all team mail)
        if isinstance(m, dict) and m.get("kind") not in KINDS:
            continue                    # a newer kind: leave it for a newer Questline
        if not valid_message(m):
            os.replace(path, path + ".bad")
            continue
        out.append((f, m))
    return out


def sync(root, name, outbox, handled):
    """The 30-second job: send what waits in my outbox, then read my inbox.
    Returns (one post() result per outbox item, take_inbox() messages)."""
    results = post(root, outbox) if outbox else []
    return results, take_inbox(root, name, handled)
