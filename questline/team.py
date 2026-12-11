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
          inbox\\            this person's mailbox (sending quests comes in v0.23.1)
"""
import datetime
import getpass
import os
import re
import socket

LOG_FILE = "team_log.txt"
PEOPLE = "people"
PROFILE = "profile.txt"
INBOX = "inbox"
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


def mail_count(root, name):
    """How many messages wait in my inbox (one folder listing; empty until v0.23.1)."""
    d = os.path.join(person_dir(root, name), INBOX)
    if not os.path.isdir(d) and os.path.isdir(os.path.join(root, PEOPLE)):
        return 0                # the folder is there, my inbox isn't (yet): nothing waits
    return sum(1 for e in os.listdir(d) if not e.endswith(".tmp"))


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
