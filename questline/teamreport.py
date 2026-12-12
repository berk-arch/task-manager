"""The team report (v0.23.6): one Excel file with everyone's shared quests, for the supervisor.

No Qt. No Excel files are merged: the admin's Questline opens everyone's locked shared file in
the team folder (teamlock.open_all, with the admin password) and writes one new workbook. The
juniors export or send nothing. `make()` is the background job (it reads the team folder).

What is in it: the open quests of everyone's shared chapters, plus the quests sent between
colleagues, each listed once, under the person who has it now ("From Berk"). A quest someone
sent is listed under the sender only when the receiver's file doesn't show it (an older
Questline, nothing written yet).

Sheets: "Summary" (one row per person, also those who can't be read) and "Open quests", with
the supervisor's yellow columns and rows as in the Ctrl+E report (report.py).
"""
import datetime
import os

from . import overview, report, teamlock
from .config import DUE_SOON_DAYS, IMPORTANCE
from .report import (AMB_BG, AMB_FG, BLUE_BG, BLUE_FG, GREY_BG, HEAD_BG, HEAD_FG, INK, MUTED,
                     RED_BG, RED_FG, YOU_BG, YOU_HEAD, ZEBRA, long_date, tell_line)
from .store import parse_date

FILE_PATTERN = "Team report %s.xlsx"          # % date, YYYY-MM-DD
TIME_LIMIT_S = 60       # the background job's limit: writing ~1 ms per quest row (4,000 rows
                        # took 4 s on a fast PC), so a big team on a slow PC stays inside it
TITLE = "Team report"
STATUS = {"locked": "Locked", "waiting": "Waiting"}       # anything else: "Ready"
STATE_WORDS = {"ready": "Shared", "nothing": "Shares nothing",
               "not yet": "Can't be read yet", "damaged": "File damaged",
               "old version": "Old version"}


def file_name(today):
    return FILE_PATTERN % today.isoformat()


def _text(v):
    return v if isinstance(v, str) else ""


def _quests(chapters):
    """(chapter name, quest) from a list of chapters someone wrote (checked part by part)."""
    for c in chapters if isinstance(chapters, list) else []:
        if not (isinstance(c, dict) and isinstance(c.get("name"), str)
                and isinstance(c.get("quests"), list)):
            continue
        for q in c["quests"]:
            if isinstance(q, dict) and isinstance(q.get("title"), str):
                yield c["name"], q


def _row(person, chapter, q, now):
    due = parse_date(_text(q.get("due")))
    days = (due - now.date()).days if due else None
    if overview.is_late(q, now):
        state = "overdue"
    elif days is not None and days <= DUE_SOON_DAYS:
        state = "soon"
    else:
        state = ""
    who = []
    if _text(q.get("from")):
        who.append("From " + q["from"])
    if _text(q.get("with")):
        who.append("With " + q["with"])
    imp = q.get("importance")
    imp = imp if isinstance(imp, int) and 0 <= imp < len(IMPORTANCE) else 1
    return {"person": person, "chapter": chapter, "title": q["title"],
            "importance": IMPORTANCE[imp], "imp": imp,
            "due": due, "due_time": _text(q.get("due_time")), "days": days, "state": state,
            "status": STATUS.get(q.get("state"), "Ready"), "who": " · ".join(who), "more": 0,
            "from": _text(q.get("from")), "with": _text(q.get("with"))}


def _urgency(r):
    return (r["state"] != "overdue", r["due"] is None, r["due"] or datetime.date.max,
            r["due_time"] or "99", -r["imp"], r["title"].lower())


def collect(people, now, me="", mine_private=None, mine_sent=None):
    """Everything the team report shows, as plain data.
    people: teamlock.open_all(); me, mine_private, mine_sent: the admin's own shared chapters
    and sent quests, made just now (fresher than their file in the team folder)."""
    persons, rows_by, held = [], {}, []
    for p in people:
        name = p["name"]
        if name == me:
            private = mine_private
            sent = mine_sent
            state = "ready" if private and private.get("chapters") else "nothing"
            detail = len(private["chapters"]) if state == "ready" else ""
            updated = now.strftime("%Y-%m-%d %H:%M")
        else:
            private, sent = p.get("private"), p.get("sent")
            state, detail, updated = p["state"], p.get("detail", ""), p.get("updated", "")
            if state == "ready" and not overview.valid(private):
                state, detail, private = "damaged", "", None
        rows, keys = [], set()
        for chapter, q in _quests(private.get("chapters") if isinstance(private, dict) else []):
            r = _row(name, chapter, q, now)
            if r["with"]:
                held.append(r)          # sent away: listed under the one who has it now
                continue
            keys.add((r["title"], r["from"]))
            rows.append(r)
        for chapter, q in _quests(sent):
            r = _row(name, chapter, q, now)
            if r["with"]:
                held.append(r)
            elif r["from"] and (r["title"], r["from"]) not in keys:
                keys.add((r["title"], r["from"]))
                rows.append(r)
        rows.sort(key=_urgency)
        if isinstance(private, dict):
            for c in private.get("chapters", []):
                more = c.get("more", 0) if isinstance(c, dict) else 0
                if isinstance(more, int) and more > 0:
                    rows.append({"person": name, "chapter": c["name"], "more": more})
        rows_by[name] = (rows, keys)
        persons.append({"name": name, "state": state, "detail": detail,
                        "version": p.get("version", ""), "updated": updated})
    # a quest someone sent shows under the receiver; under the sender only if it isn't there
    seen = set()
    for r in held:
        receiver = rows_by.get(r["with"])
        if (receiver and (r["title"], r["person"]) in receiver[1]) \
                or (r["person"], r["title"], r["with"]) in seen:
            continue
        seen.add((r["person"], r["title"], r["with"]))
        rows_by[r["person"]][0].append(r)
    order = sorted(persons, key=lambda p: (p["name"] != me, p["name"].lower()))
    all_rows = []
    for p in order:
        rows = rows_by[p["name"]][0]
        listed = [r for r in rows if not r["more"]]
        more = [r for r in rows if r["more"]]
        listed.sort(key=_urgency)
        all_rows += listed + more
        p.update(open=len(listed) + sum(r["more"] for r in more),
                 overdue=sum(1 for r in listed if r["state"] == "overdue"),
                 waiting=sum(1 for r in listed if r["status"] == "Waiting"),
                 locked=sum(1 for r in listed if r["status"] == "Locked"))
    totals = {"people": len(order), "ready": sum(1 for p in order if p["state"] == "ready"),
              "open": sum(p["open"] for p in order),
              "overdue": sum(p["overdue"] for p in order),
              "waiting": sum(p["waiting"] for p in order)}
    return {"today": now.date(), "people": order, "rows": all_rows, "totals": totals}


def state_text(p):
    if p["state"] == "ready":
        return "%d chapter%s" % (p["detail"], "" if p["detail"] == 1 else "s")
    if p["state"] == "old version":
        return "Old version (%s)" % (p["detail"] or "?")
    return STATE_WORDS.get(p["state"], p["state"])


def updated_text(text):
    try:
        t = datetime.datetime.strptime(text, "%Y-%m-%d %H:%M")
    except (TypeError, ValueError):
        return ""
    return t.strftime("%d %b %H:%M").lstrip("0")


HOW_TO = [
    "How to use this file",
    "•  The open quests each person shares, and the quests sent between colleagues.",
    "      Each quest is listed once, under the person who has it now.",
    "•  The sheet “Open quests” has one row per quest. Its yellow columns are for you:",
    "      “Supervisor's priority”: pick Low, Normal, High or Critical from the list in the cell.",
    "      “Supervisor's comments”: type anything you like.",
    "•  To add a quest, type it in the empty yellow rows at the bottom of “Open quests”.",
    "•  Use the ▾ arrows in the header row to filter (for example only one person).",
    "•  Red = overdue.  Amber = due within 2 days.  “Locked” = waits for another quest first.",
]


def write_xlsx(path, data, name=""):
    """Write the team report to `path` (replacing it). Raises ImportError without openpyxl
    and OSError if it can't be written (folder missing, the file open in Excel...)."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Protection
    from openpyxl.utils import get_column_letter

    today = data["today"]
    k = report.Kit(name, today)
    F, fill = k.F, k.fill
    wb = Workbook()

    # ------------------------------------------------ Summary
    ws = wb.active
    ws.title = "Summary"
    k.page(ws, TITLE, landscape=False)
    for col, w in zip("ABCDEFGHI", (3, 24, 20, 10, 10, 10, 10, 15, 3)):
        ws.column_dimensions[col].width = w
    ws["B2"] = TITLE
    ws["B2"].font = F(size=20, bold=True, color=INK)
    ws["B3"] = "%s  ·  %sfrom Questline" % (long_date(today),
                                           ("prepared by %s  ·  " % name) if name else "")
    ws["B3"].font = F(size=10, color=MUTED)
    t = data["totals"]
    kpis = [("People sharing", "%d of %d" % (t["ready"], t["people"]), GREY_BG, INK),
            ("Open quests", t["open"], GREY_BG, INK),
            ("Overdue", t["overdue"], RED_BG, RED_FG),
            ("Waiting on others", t["waiting"], BLUE_BG, BLUE_FG)]
    for (label, val, bg, fg), cols in zip(kpis, ((2, 3), (4, 5), (6, 7), (8, 8))):
        c0 = cols[0]
        if cols[1] != cols[0]:
            ws.merge_cells(start_row=5, start_column=cols[0], end_row=5, end_column=cols[1])
            ws.merge_cells(start_row=6, start_column=cols[0], end_row=6, end_column=cols[1])
        v = ws.cell(row=5, column=c0, value=val)
        v.font = F(size=22, bold=True, color=fg)
        lab = ws.cell(row=6, column=c0, value=label)
        lab.font = F(size=9, color=fg)
        for r in (5, 6):
            for col in range(cols[0], cols[1] + 1):
                ws.cell(row=r, column=col).fill = fill(bg)
            ws.cell(row=r, column=c0).alignment = Alignment(horizontal="center",
                                                            vertical="center")
    ws.row_dimensions[5].height = 36
    ws.row_dimensions[6].height = 18
    ws["B8"] = "By person"
    ws["B8"].font = F(size=13, bold=True, color=INK)
    heads = ["Person", "Shared", "Open", "Overdue", "Waiting", "Locked", "Updated"]
    for i, h in enumerate(heads):
        c = ws.cell(row=9, column=2 + i, value=h)
        c.font = F(bold=True, color=HEAD_FG)
        c.fill = fill(HEAD_BG)
        c.alignment = Alignment(horizontal="left" if i < 2 else "center", vertical="center")
    ws.row_dimensions[9].height = 22
    r = 10
    for n, p in enumerate(data["people"]):
        vals = [p["name"], state_text(p), p["open"], p["overdue"], p["waiting"], p["locked"],
                updated_text(p["updated"])]
        for i, val in enumerate(vals):
            c = ws.cell(row=r, column=2 + i, value=val)
            c.border = k.bottom
            c.alignment = Alignment(horizontal="left" if i < 2 else "center", vertical="center")
            if n % 2:
                c.fill = fill(ZEBRA)
        if p["state"] != "ready":
            ws.cell(row=r, column=3).font = F(italic=True, color=RED_FG if p["state"] in (
                "old version", "damaged", "not yet") else MUTED)
        if p["overdue"]:
            ws.cell(row=r, column=5).font = F(bold=True, color=RED_FG)
        ws.row_dimensions[r].height = 20
        r += 1
    if not data["people"]:
        ws.cell(row=r, column=2, value="Nobody in the team folder yet.").font = F(
            italic=True, color=MUTED)
        r += 1
    r += 1
    lines = HOW_TO + ["•  " + tell_line(name)]
    for i, line in enumerate(lines):
        c = ws.cell(row=r + i, column=2, value=line)
        last_line = i == len(lines) - 1
        c.font = F(size=12 if i == 0 else 10, bold=i == 0 or last_line,
                   color=INK if i == 0 else (YOU_HEAD if last_line else MUTED))
        for col in range(2, 9):
            ws.cell(row=r + i, column=col).fill = fill(YOU_BG)
    k.lock(ws, filters=False)

    # ------------------------------------------------ Open quests
    ws = wb.create_sheet("Open quests")
    cols = [("Person", 16), ("Chapter", 20), ("Quest", 44), ("Importance", 12),
            ("Supervisor's priority ✎", 15), ("Deadline", 17), ("Days left", 10),
            ("Status", 11), ("From / With", 20), ("Supervisor's comments ✎", 40)]
    P, C = 5, 10                                   # the supervisor's two columns (1-based)
    centre = (3, 4, 5, 6, 7)
    H = 3
    k.page(ws, "Team: open quests", title_rows="%d:%d" % (H, H))
    k.title_row(ws, "Team: open quests", len(cols))
    hint = ws.cell(row=2, column=1, value=(
        "✎ The yellow columns and the yellow rows at the bottom are for your changes; "
        "everything else is locked.  Use the ▾ arrows to filter.  " + tell_line(name)))
    hint.font = F(size=10, italic=True, color=YOU_HEAD)
    ws.row_dimensions[2].height = 20
    k.head(ws, H, cols, centre=centre, mine=(P - 1, C - 1))
    imp_font = {"Critical": F(bold=True, color=RED_FG), "High": F(bold=True, color=AMB_FG),
                "Normal": F(color=INK), "Low": F(color=MUTED)}
    rows = data["rows"]
    more_rows = []
    for n, q in enumerate(rows):
        r = H + 1 + n
        if q["more"]:
            more_rows.append(r)
            vals = [q["person"], q["chapter"],
                    "... and %d more open quest%s (not listed)"
                    % (q["more"], "" if q["more"] == 1 else "s")]
            for col in range(1, len(cols) + 1):
                c = ws.cell(row=r, column=col, value=vals[col - 1] if col <= 3 else None)
                c.font = F(italic=True, color=MUTED)
                c.alignment = Alignment(vertical="center")
                c.border = k.bottom
            ws.row_dimensions[r].height = 22
            continue
        if q["state"] == "overdue":
            left = ("%d late" % -q["days"]) if q["days"] is not None and q["days"] < 0 \
                else "late"
        elif q["days"] == 0:
            left = "today"
        else:
            left = q["days"]
        due = q["due"]
        if due and q["due_time"]:
            try:
                h, m = (int(x) for x in q["due_time"].split(":"))
                due = datetime.datetime.combine(due, datetime.time(h, m))
            except ValueError:
                pass
        vals = [q["person"], q["chapter"], q["title"], q["importance"], None, due, left,
                q["status"], q["who"], None]
        for i, val in enumerate(vals):
            c = ws.cell(row=r, column=i + 1, value=val)
            c.alignment = Alignment(vertical="center", wrap_text=i in (2, 8, 9),
                                    horizontal="center" if i in centre else "left")
            c.border = k.bottom
            if n % 2:
                c.fill = fill(ZEBRA)
        ws.cell(row=r, column=6).number_format = ("ddd dd mmm hh:mm"
                                                  if isinstance(due, datetime.datetime)
                                                  else "ddd dd mmm")
        ws.cell(row=r, column=4).font = imp_font.get(q["importance"], F())
        if q["state"]:
            bg, fg = (RED_BG, RED_FG) if q["state"] == "overdue" else (AMB_BG, AMB_FG)
            for col in (6, 7):
                ws.cell(row=r, column=col).fill = fill(bg)
                ws.cell(row=r, column=col).font = F(bold=True, color=fg)
        if q["status"] == "Locked":
            ws.cell(row=r, column=8).font = F(color=MUTED, italic=True)
        elif q["status"] == "Waiting":
            ws.cell(row=r, column=8).font = F(color=BLUE_FG)
        ws.row_dimensions[r].height = 30
    last = H + len(rows)
    report.supervisor_cells(k, ws, H, last, len(cols), P, C, centre, wrap=(3, 9, C),
                            date_col=6, imp_col=4, name=name)
    for r in more_rows:                       # "... and N more" rows: nothing to fill in
        for col in (P, C):
            c = ws.cell(row=r, column=col)
            c.fill = fill("FFFFFF")
            c.protection = Protection(locked=True)
    if not rows:
        ws.cell(row=H + 1, column=3, value="No open quests shared yet.").font = F(
            italic=True, color=MUTED)
    ws.freeze_panes = "D%d" % (H + 1)
    ws.auto_filter.ref = "A%d:%s%d" % (H, get_column_letter(len(cols)), max(last, H + 1))
    k.lock(ws)

    wb.active = 1                    # opens on "Open quests"
    for sheet in wb.worksheets:
        sheet.sheet_view.tabSelected = sheet is wb.worksheets[1]
    wb.properties.creator = "Questline"
    wb.properties.title = TITLE
    tmp = path + ".tmp"
    wb.save(tmp)
    os.replace(tmp, path)            # never a half-written file under the real name
    return path


def make(root, folder, me, password, mine_private, mine_sent, now, replace=False):
    """The background job behind Team report... Returns (state, value):
    ("wrong" | "not admin", None); ("no folder", folder); ("exists", path) when today's file
    is there and `replace` is False (the window asks first); ("not saved", reason) when it
    can't be written (open in Excel?); ("saved", (path, people)).
    Raises OSError only when the team folder can't be reached."""
    state, people = teamlock.open_all(root, me, password)
    if state != "ok":
        return state, None
    if not folder or not os.path.isdir(folder):
        return "no folder", folder
    path = os.path.join(folder, file_name(now.date()))
    if os.path.exists(path) and not replace:
        return "exists", path
    data = collect(people, now, me, mine_private, mine_sent)
    try:
        write_xlsx(path, data, me)
    except OSError as e:
        return "not saved", e.strerror or str(e)
    return "saved", (path, data["people"])
