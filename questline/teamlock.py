"""The admin password and the locked (encrypted) shared files (v0.23.5). No Qt.

Only the admin (the person who set the password) can open what people share for the team
report. Quests sent between colleagues are not locked (see overview.build_sent).

How it works, with the standard library only (basic encryption, not bank-grade):
- The admin's Questline makes a key pair once: a public "padlock" and a private key. Both go
  into report_lock.txt in the team folder. The private key is locked with a key made from the
  admin's password (hashlib.pbkdf2_hmac), so it is useless without the password. The password
  itself is never saved.
- Everyone's Questline locks its shared chapters with the padlock: a new random key per file
  encrypts the data (a SHA-256 key stream, checked with HMAC), and the padlock locks that
  random key (RSA). Only the private key opens it again, so even the writer can't read it back.
- The way it works is public (the code is on GitHub); what keeps the data closed is the
  password, which is never in the code.

The folder functions (read_lock, set_up, change, check, publish) touch the team folder, so they
only run in the background helper (team_link.py). They raise OSError when it can't be reached.
"""
import base64
import binascii
import hashlib
import hmac
import json
import os
import secrets

from . import team

LOCK_FILE = "report_lock.txt"
FORMAT = 1                  # report_lock.txt
SHARED_FORMAT = 2           # overview.json from v0.23.5 on (1 = the plain v0.23.4 file)
NOTICE = "Private team data. Do not try to decrypt."
BITS = 2048
ROUNDS = 200_000            # pbkdf2 rounds: about 0.1-0.2 s per password check
MIN_PASSWORD = 6
E = 65537
FIRST_VERSION = (0, 23, 5)  # Questlines older than this still write plain files

_SMALL_PRIMES = [p for p in range(3, 2000) if all(p % d for d in range(2, int(p ** 0.5) + 1))]


# ---------------------------------------------------------------- the key pair
def _probably_prime(n, rounds=40):
    if n < 2:
        return False
    for p in _SMALL_PRIMES:
        if n % p == 0:
            return n == p
    d, s = n - 1, 0
    while d % 2 == 0:
        d //= 2
        s += 1
    for _ in range(rounds):
        x = pow(secrets.randbelow(n - 3) + 2, d, n)
        if x in (1, n - 1):
            continue
        for _ in range(s - 1):
            x = pow(x, 2, n)
            if x == n - 1:
                break
        else:
            return False
    return True


def _prime(bits):
    while True:
        n = secrets.randbits(bits) | (3 << (bits - 2)) | 1   # top two bits: n*m has 2*bits
        if _probably_prime(n):
            return n


def new_keys(bits=BITS):
    """(n, d): the padlock (n, with E) and the private key d."""
    while True:
        p, q = _prime(bits // 2), _prime(bits // 2)
        phi = (p - 1) * (q - 1)
        if p != q and phi % E:
            return p * q, pow(E, -1, phi)


# ---------------------------------------------------------------- sealing bytes with a key
def _stream(key, nonce, size):
    out = bytearray()
    counter = 0
    while len(out) < size:
        out += hashlib.sha256(key + nonce + counter.to_bytes(8, "big")).digest()
        counter += 1
    return bytes(out[:size])


def _mac(key, nonce, data):
    return hmac.new(hashlib.sha256(b"mac" + key).digest(), nonce + data, hashlib.sha256).hexdigest()


def seal(key, plain):
    """Encrypt bytes with a 32-byte key: {"nonce" (hex), "data" (base64), "mac" (hex)}."""
    nonce = secrets.token_bytes(16)
    data = bytes(a ^ b for a, b in zip(plain, _stream(key, nonce, len(plain))))
    return {"nonce": nonce.hex(), "data": base64.b64encode(data).decode("ascii"),
            "mac": _mac(key, nonce, data)}


def unseal(key, box):
    """The bytes back, or ValueError (wrong key, or the file was changed or damaged)."""
    try:
        nonce = bytes.fromhex(box["nonce"])
        data = base64.b64decode(box["data"], validate=True)
        mac = box["mac"]
    except (KeyError, TypeError, ValueError, AttributeError, binascii.Error):
        raise ValueError("damaged") from None
    if not isinstance(mac, str) or not hmac.compare_digest(mac, _mac(key, nonce, data)):
        raise ValueError("wrong key or damaged")
    return bytes(a ^ b for a, b in zip(data, _stream(key, nonce, len(data))))


def _password_key(password, salt):
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, ROUNDS)


# ---------------------------------------------------------------- the lock file
def make_lock(name, pc, password, now, keys=None):
    """A new report_lock.txt (as a dict) for the admin `name`."""
    n, d = keys or new_keys()
    salt = secrets.token_bytes(16)
    return {"notice": NOTICE, "format": FORMAT, "admin": name, "pc": pc,
            "set": team.stamp(now), "n": "%x" % n, "e": E, "salt": salt.hex(),
            "key": seal(_password_key(password, salt), ("%x" % d).encode("ascii"))}


def valid_lock(lock):
    try:
        return (isinstance(lock, dict) and isinstance(lock.get("admin"), str)
                and int(lock["n"], 16) > 0 and isinstance(lock.get("key"), dict)
                and bytes.fromhex(lock["salt"]) is not None)
    except (KeyError, TypeError, ValueError):
        return False


def fingerprint(lock):
    """A short name for the padlock: a file locked with another padlock can't be opened."""
    return hashlib.sha256(lock["n"].encode("ascii")).hexdigest()[:16]


def open_key(lock, password):
    """The private key, or None when the password is wrong."""
    try:
        raw = unseal(_password_key(password, bytes.fromhex(lock["salt"])), lock["key"])
        return int(raw.decode("ascii"), 16)
    except (ValueError, KeyError, UnicodeDecodeError):
        return None


def relock(lock, old, new, now):
    """The same padlock (so shared files stay readable) with a new password; None if `old`
    is wrong."""
    d = open_key(lock, old)
    if d is None:
        return None
    salt = secrets.token_bytes(16)
    out = dict(lock)
    out.update(salt=salt.hex(), set=team.stamp(now),
               key=seal(_password_key(new, salt), ("%x" % d).encode("ascii")))
    return out


# ---------------------------------------------------------------- locking a shared file
def lock_data(lock, obj):
    """Lock a JSON-able object with the padlock: only the admin's private key opens it."""
    n = int(lock["n"], 16)
    size = (n.bit_length() + 7) // 8
    key = secrets.token_bytes(32)
    m = int.from_bytes(secrets.token_bytes(size - 1 - 32) + key, "big")    # m < n
    box = seal(key, json.dumps(obj, ensure_ascii=False).encode("utf-8"))
    box["lock"] = fingerprint(lock)
    box["key"] = "%x" % pow(m, int(lock.get("e", E)), n)
    return box


def open_data(lock, d, box):
    """The object back; ValueError when it was locked with another padlock or is damaged."""
    if not isinstance(box, dict) or box.get("lock") != fingerprint(lock):
        raise ValueError("another padlock")
    n = int(lock["n"], 16)
    try:
        m = pow(int(box["key"], 16), d, n)
    except (KeyError, TypeError, ValueError):
        raise ValueError("damaged") from None
    key = (m % (1 << 256)).to_bytes(32, "big")
    try:
        return json.loads(unseal(key, box).decode("utf-8"))
    except UnicodeDecodeError:
        raise ValueError("damaged") from None


# ---------------------------------------------------------------- the team folder (background)
def _lock_path(root):
    return os.path.join(root, LOCK_FILE)


def read_lock(root):
    """report_lock.txt, or None when nobody set the admin password yet (or it is damaged)."""
    if not os.path.isdir(os.path.join(root, team.PEOPLE)):
        raise OSError("The team folder can't be reached.")
    try:
        with open(_lock_path(root), encoding="utf-8") as f:
            lock = json.load(f)
    except FileNotFoundError:
        return None
    except ValueError:
        return None
    return lock if valid_lock(lock) else None


def _write_lock(root, lock):
    path = _lock_path(root)
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        json.dump(lock, f, ensure_ascii=False, indent=1)
    os.replace(path + ".tmp", path)


def set_up(root, name, pc, password, now, keys=None):
    """Become the admin. ("ok", lock), or ("taken", lock) when someone was faster."""
    old = read_lock(root)
    if old is not None:
        return "taken", old
    lock = make_lock(name, pc, password, now, keys)
    try:                                # v0.23.9: only one of two PCs setting up at the same
        fd = os.open(_lock_path(root), os.O_CREAT | os.O_EXCL | os.O_WRONLY)   # moment wins
    except FileExistsError:
        return "taken", read_lock(root)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(lock, f, ensure_ascii=False, indent=1)
    return "ok", lock


def change(root, name, old, new, now):
    """("ok", lock) | ("wrong", lock) | ("not admin", lock or None)."""
    lock = read_lock(root)
    if lock is None or lock["admin"] != name:
        return "not admin", lock
    out = relock(lock, old, new, now)
    if out is None:
        return "wrong", lock
    _write_lock(root, out)
    return "ok", out


def version_tuple(text):
    try:
        return tuple(int(x) for x in str(text).split("."))
    except ValueError:
        return ()


def open_all(root, name, password):
    """Open everyone's shared file with the admin password. ("wrong" | "not admin", None), or
    ("ok", people): each person {"name", "version", "state", "detail", "updated", "private"
    (the opened shared chapters, or None), "sent" (their open sent quests, or None)}.
    state: "ready" (detail = the number of chapters), "nothing", "old version" (detail = their
    version), "not yet" (locked with another padlock, or not written since the admin password
    was set), "damaged"."""
    lock = read_lock(root)
    if lock is None or lock["admin"] != name:
        return "not admin", None
    d = open_key(lock, password)
    if d is None:
        return "wrong", None
    out = []
    for p in team.people_overviews(root):
        data = p.get("overview")
        state, detail, inner = _open_one(lock, d, p)
        sent = data.get("sent") if (isinstance(data, dict)
                                    and data.get("format") == SHARED_FORMAT) else None
        out.append({"name": p["name"], "version": p.get("version", ""), "state": state,
                    "detail": detail, "private": inner,
                    "sent": sent if isinstance(sent, list) else None,
                    "updated": data.get("updated", "") if isinstance(data, dict) else ""})
    return "ok", out


def _open_one(lock, d, p):
    """(state, detail, opened shared chapters or None) for one person."""
    data = p.get("overview")
    if not isinstance(data, dict) or data.get("format") != SHARED_FORMAT:
        if version_tuple(p.get("version")) < FIRST_VERSION:
            return "old version", p.get("version") or "?", None
        return "not yet", "", None
    if not data.get("shares"):
        return "nothing", "", None
    box = data.get("private")
    if not isinstance(box, dict):
        return "not yet", "", None
    try:
        inner = open_data(lock, d, box)
    except ValueError as e:
        return ("not yet" if str(e) == "another padlock" else "damaged"), "", None
    chapters = inner.get("chapters") if isinstance(inner, dict) else None
    if not isinstance(chapters, list):
        return "damaged", "", None
    return "ready", len(chapters), inner


def team_view(root):
    """What the Team window reads: everyone (with their shared file) and who the admin is."""
    return {"people": team.people_overviews(root), "lock": read_lock(root)}


def publish(root, name, sent, private, version, now, last=None):
    """Write my shared file (every 10 minutes, and after Share...): the sent quests open, the
    shared chapters locked with the admin's padlock. Before an admin exists the shared chapters
    are not written at all. Returns a signature; nothing is written when it equals `last`."""
    lock = read_lock(root)
    shares = bool(private and private.get("chapters"))
    fp = fingerprint(lock) if lock is not None else None
    sig = hashlib.sha256(json.dumps([sent, private, fp, version], sort_keys=True,
                                    ensure_ascii=False).encode("utf-8")).hexdigest()
    if sig == last:
        return sig
    data = {"notice": NOTICE, "format": SHARED_FORMAT, "name": name, "version": version,
            "updated": team.stamp(now), "sent": sent, "shares": shares,
            "private": lock_data(lock, private) if (shares and lock is not None) else None}
    team.write_overview(root, name, data)
    return sig
