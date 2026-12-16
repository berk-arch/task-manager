"""The open quests report (Phase 13): an Excel file for your supervisor.

No Qt here. `collect()` gathers the numbers from the store; `write_xlsx()` writes the file with
openpyxl, which is imported only when a report is written, so Questline still starts on a PC
without it (`have_openpyxl()` tells the UI).

The workbook has three sheets: Summary, Open quests, Done (30 days). Everything is locked
except, on the Open quests sheet, the yellow "Supervisor's priority" and "Supervisor's
comments" columns and a few empty yellow rows at the bottom for new quests. The filter
arrows keep working. There is no password: the lock only prevents accidental changes.
"""
import os
import datetime
import importlib.util
from urllib.parse import urlsplit

from . import daycount
from .config import IMPORTANCE
from .store import closed

FILE_PATTERN = "Open quests %s.xlsx"          # % date, YYYY-MM-DD
DONE_DAYS = 30
WEEK_DAYS = 7
NEW_ROWS = 10                                  # empty rows for quests the supervisor adds
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August",
          "September", "October", "November", "December"]
DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]

# colours (no leading #)
INK, MUTED, LINE = "1F2937", "6B7280", "D9DEE5"
HEAD_BG, HEAD_FG = "1F2A37", "FFFFFF"
ZEBRA = "F6F8FA"
RED_BG, RED_FG = "FDE2E1", "B42318"
AMB_BG, AMB_FG = "FEF0C7", "B54708"
TEAL_BG, TEAL_FG = "D1FADF", "067647"
BLUE_BG, BLUE_FG = "DCEBFF", "1D4ED8"
GREY_BG = "EEF1F4"
YOU_BG, YOU_HEAD = "FFF7D1", "B7791F"       # the supervisor's cells: yellow
DONE_HEAD = "067647"
BAR = "2EA79A"


def have_openpyxl():
    return importlib.util.find_spec("openpyxl") is not None


def file_name(today):
    return FILE_PATTERN % today.isoformat()


def default_folder():
    docs = os.path.join(os.path.expanduser("~"), "Documents")
    return docs if os.path.isdir(docs) else os.path.expanduser("~")


def long_date(d):
    return "%s %02d %s %d" % (DAYS[d.weekday()], d.day, MONTHS[d.month - 1], d.year)


def _date(s):
    try:
        return datetime.date.fromisoformat(s)
    except (TypeError, ValueError):
        return None


def _done_on(q):
    try:
        return datetime.datetime.fromisoformat(q["done_at"]).date()
    except (TypeError, ValueError):
        return None


def jira_key(url):
    """'https://jira.x.com/browse/ENG-123' -> 'ENG-123'; other links -> 'Link'."""
    path = urlsplit(url).path.rstrip("/")
    last = path.rsplit("/", 1)[-1] if path else ""
    if "-" in last and last.split("-")[-1].isdigit():
        return last
    return "Link"


def light(hexc, k=0.72):
    """A pale version of a category colour, for its tag."""
    h = (hexc or "").lstrip("#")
    if len(h) != 6:
        return ""
    try:
        r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    except ValueError:
        return ""
    return "%02X%02X%02X" % tuple(int(c + (255 - c) * k) for c in (r, g, b))


def chapter_choices(store):
    """[(chapter id, name)] in the order of the chapter list (Inbox first, Loose last)."""
    return [(c["id"], c["name"]) for c in store.user_chapters_in_order()]


# ---------------------------------------------------------------- the numbers
def collect(store, skip=(), now=None):
    """Everything the report shows, as plain Python data. `skip` = chapter ids left out."""
    now = now or datetime.datetime.now()
    today = now.date()
    skip = set(skip)
    chapters = [(cid, name) for cid, name in chapter_choices(store) if cid not in skip]
    order = {cid: i for i, (cid, _) in enumerate(chapters)}
    since = today - datetime.timedelta(days=DONE_DAYS)

    def in_report(q):
        return q["chapter"] in order

    open_rows, done_rows, cancelled30 = [], [], 0
    for qid, q in store.quests.items():
        if not in_report(q):
            continue
        if q.get("cancelled"):                  # Phase 16: not open; only counted
            try:
                when = datetime.datetime.fromisoformat(q["cancelled"]).date()
            except ValueError:
                when = None
            if when is not None and when >= since:
                cancelled30 += 1
            continue
        if q["done"]:
            d = _done_on(q)
            if d is not None and d >= since:
                done_rows.append({"date": d, "cid": q["chapter"],
                                  "chapter": store.chapter(q["chapter"])["name"],
                                  "title": q["title"], "category": q["category"],
                                  "cat_color": store.cat_color(q["category"]) or "",
                                  "result": q.get("result", "")})          # v0.24.3
            continue
        open_rows.append(_open_row(store, qid, now))
    open_rows.sort(key=lambda r: (order[r["cid"]], r["key"]))
    done_rows.sort(key=lambda r: (r["date"], r["title"].lower()), reverse=True)

    per_chapter = []
    for cid, name in chapters:
        rows = [r for r in open_rows if r["cid"] == cid]
        done, total = store.progress(cid)
        if not total:
            continue
        per_chapter.append({
            "name": name, "open": len(rows),
            "available": sum(1 for r in rows if not r["blocked"]),
            "overdue": sum(1 for r in rows if r["state"] == "overdue"),
            "week": sum(1 for r in rows if r["state"] != "overdue" and r["days"] is not None
                        and r["days"] <= WEEK_DAYS),
            "done30": sum(1 for r in done_rows if r["cid"] == cid),
            "progress": done / total})
    totals = {"open": len(open_rows),
              "available": sum(1 for r in open_rows if not r["blocked"]),
              "overdue": sum(1 for r in open_rows if r["state"] == "overdue"),
              "week": sum(c["week"] for c in per_chapter),
              "waiting": sum(1 for r in open_rows if r["waiting"]),
              "done30": len(done_rows), "cancelled30": cancelled30}
    day, week = daycount.today_and_week(store.quests, today, keep=in_report)     # Phase 18
    return {"today": today, "open": open_rows, "done": done_rows,
            "chapters": per_chapter, "totals": totals, "days": {"today": day, "week": week}}


def _open_row(store, qid, now):
    q = store.quests[qid]
    due = _date(q["due"])
    state = store.due_state(qid, now)
    days = (due - now.date()).days if due else None
    blocked = []
    if store.status(qid) == "locked":
        if q["kind"] == "side" and q["deps"]:
            deps = q["deps"][:1]
        else:
            deps = store.waits_for(qid)
        blocked = [store.quests[d]["title"] for d in deps
                   if d in store.quests and not closed(store.quests[d])]
        if not blocked:
            blocked = ["an unfinished quest"]
    parts = []
    if blocked:
        parts.append("Blocked by: " + "; ".join(blocked))
    if q["waiting"]:
        parts.append("Waiting for: " + (q["waiting_on"] or "someone"))
    subs = q["subtasks"]
    url = q.get("jira_url") or ""
    return {
        "cid": q["chapter"], "chapter": store.chapter(q["chapter"])["name"],
        "title": q["title"], "category": q["category"],
        "cat_color": store.cat_color(q["category"]) or "",
        "importance": IMPORTANCE[q["importance"]] if 0 <= q["importance"] < len(IMPORTANCE)
        else IMPORTANCE[1],
        "due": due, "due_time": q["due_time"], "days": days, "state": state,
        "status": " · ".join(parts) or "Ready", "blocked": bool(blocked),
        "waiting": bool(q["waiting"]),
        "tasks": "%d/%d" % (sum(1 for s in subs if s.get("done")), len(subs)) if subs else "",
        "jira": jira_key(url) if url else ("Yes" if q.get("jira") else ""), "jira_url": url,
        "key": store.urgency_key(qid, now)}


# ---------------------------------------------------------------- the workbook
HOW_TO = [
    "How to use this file",
    "•  The sheet “Open quests” lists every open quest. Its yellow columns are for you:",
    "      “Supervisor's priority”: pick Low, Normal, High or Critical from the list in the cell.",
    "      “Supervisor's comments”: type anything you like.",
    "•  To add a quest, type it in the empty yellow rows at the bottom of “Open quests”.",
    "•  Everything else is locked, so the original information stays as it was.",
    "•  Use the ▾ arrows in the header row to filter (for example only one chapter).",
    "•  Red = overdue.  Amber = due within 2 days.  “Blocked” = waits for another quest first.",
]
TELL = "Changed or added something? Please tell %s"     # % name: Questline can't see this file


def tell_line(name):
    """The reminder to let the sender know about changes (the file isn't watched)."""
    return (TELL % (name or "the person who sent you this file")
            + " (a short e-mail or message is enough), because nobody is notified "
              "automatically.")


def day_numbers(ws, r, days, today, F, fill, bottom):
    """'Day numbers' box on the Summary sheet from row r (Phase 18): quests and tasks opened,
    closed and cancelled today and in the last 7 days. Returns the next free row."""
    from openpyxl.styles import Alignment
    ws.cell(row=r, column=2, value="Day numbers").font = F(size=13, bold=True, color=INK)
    ws.cell(row=r, column=4, value="Today = %s.  Last 7 days = today and the 6 days before."
            % long_date(today)).font = F(size=9, color=MUTED)
    r += 1
    for i, (text, bg) in enumerate((("Today", HEAD_BG), ("Last 7 days", HEAD_BG))):
        c0 = 3 + i * 3
        ws.merge_cells(start_row=r, start_column=c0, end_row=r, end_column=c0 + 2)
        c = ws.cell(row=r, column=c0, value=text)
        c.font = F(bold=True, color=HEAD_FG)
        c.alignment = Alignment(horizontal="center", vertical="center")
        for col in range(c0, c0 + 3):
            ws.cell(row=r, column=col).fill = fill(bg)
    ws.cell(row=r, column=2).fill = fill(HEAD_BG)
    ws.row_dimensions[r].height = 20
    r += 1
    for i, h in enumerate(["", "Opened", "Closed", "Cancelled"] + ["Opened", "Closed", "Cancelled"]):
        c = ws.cell(row=r, column=2 + i, value=h or None)
        c.font = F(bold=True, color=HEAD_FG)
        c.fill = fill(HEAD_BG)
        c.alignment = Alignment(horizontal="center", vertical="center")
    ws.row_dimensions[r].height = 20
    r += 1
    for n, (label, keys) in enumerate((("Quests", ("q_opened", "q_closed", "q_cancelled")),
                                       ("Tasks", ("t_added", "t_ticked", None)))):
        vals = [label]
        for part in ("today", "week"):
            vals += [days[part][k] if k else "–" for k in keys]
        for i, val in enumerate(vals):
            c = ws.cell(row=r, column=2 + i, value=val)
            c.border = bottom
            c.alignment = Alignment(horizontal="left" if i == 0 else "center", vertical="center")
            if i == 0:
                c.font = F(bold=True, color=INK)
            elif val == "–":
                c.font = F(color=MUTED)
            if n % 2:
                c.fill = fill(ZEBRA)
        ws.row_dimensions[r].height = 20
        r += 1
    return r


class Kit:
    """The look shared by the Excel reports (v0.23.5: also the team report): fonts, fills,
    the header row, page set-up, the title row and the sheet lock. Needs openpyxl."""

    def __init__(self, name, today):
        from openpyxl.styles import Border, Side, Protection
        self.stamp = "%s  ·  %s" % (name, long_date(today)) if name else long_date(today)
        self.bottom = Border(bottom=Side(style="thin", color=LINE))
        self.unlocked = Protection(locked=False)

    @staticmethod
    def F(**kw):
        from openpyxl.styles import Font
        kw.setdefault("name", "Calibri")
        kw.setdefault("size", 11)
        return Font(**kw)

    @staticmethod
    def fill(c):
        from openpyxl.styles import PatternFill
        return PatternFill("solid", fgColor=c)

    def head(self, ws, row, titles, bg=HEAD_BG, centre=(), mine=()):
        from openpyxl.styles import Alignment
        from openpyxl.utils import get_column_letter
        for i, (text, width) in enumerate(titles):
            c = ws.cell(row=row, column=i + 1, value=text)
            c.font = self.F(bold=True, color=HEAD_FG)
            c.fill = self.fill(YOU_HEAD if i in mine else bg)
            c.alignment = Alignment(vertical="center", wrap_text=True,
                                    horizontal="center" if i in centre else "left")
            ws.column_dimensions[get_column_letter(i + 1)].width = width
        ws.row_dimensions[row].height = 30

    def page(self, ws, title, landscape=True, title_rows=None):
        from openpyxl.worksheet.page import PageMargins
        ws.sheet_view.showGridLines = False
        ws.oddHeader.left.text = title.replace("&", "&&")
        ws.oddHeader.left.size = 9
        ws.oddHeader.right.text = self.stamp.replace("&", "&&")
        ws.oddHeader.right.size = 9
        ws.oddFooter.center.text = "Page &P of &N"
        ws.oddFooter.center.size = 9
        ws.page_margins = PageMargins(left=0.4, right=0.4, top=0.9, bottom=0.8,
                                      header=0.35, footer=0.35)
        ws.page_setup.paperSize = ws.PAPERSIZE_A4
        ws.page_setup.orientation = "landscape" if landscape else "portrait"
        ws.page_setup.fitToWidth = 1
        ws.page_setup.fitToHeight = 0
        ws.sheet_properties.pageSetUpPr.fitToPage = True
        if title_rows:
            ws.print_title_rows = title_rows

    def title_row(self, ws, title, last_col):
        from openpyxl.styles import Alignment
        ws.cell(row=1, column=1, value=title).font = self.F(size=16, bold=True, color=INK)
        c = ws.cell(row=1, column=last_col, value=self.stamp)
        c.font = self.F(size=10, color=MUTED)
        c.alignment = Alignment(horizontal="right", vertical="center")
        ws.row_dimensions[1].height = 28

    @staticmethod
    def lock(ws, filters=True):
        ws.protection.sheet = True          # no password: only stops accidental changes
        ws.protection.autoFilter = not filters      # False = filtering allowed
        ws.protection.formatColumns = False         # columns can still be widened
        ws.protection.formatRows = False
        ws.protection.sort = True


def supervisor_cells(k, ws, H, last, ncols, P, C, centre, wrap, date_col, imp_col, name):
    """The supervisor's part of an "Open quests" sheet: the yellow priority (column P) and
    comment (column C) cells on rows H+1..last, then NEW_ROWS empty yellow rows for new
    quests, with their lists and tips. Returns the last new row."""
    from openpyxl.styles import Alignment
    from openpyxl.worksheet.datavalidation import DataValidation
    from openpyxl.utils import get_column_letter
    F, fill = k.F, k.fill
    for r in range(H + 1, last + 1):
        for col in (P, C):
            c = ws.cell(row=r, column=col)
            c.fill = fill(YOU_BG)
            c.protection = k.unlocked
            c.alignment = Alignment(vertical="center", wrap_text=col == C,
                                    horizontal="center" if col == P else "left")
    sep = last + 1
    c = ws.cell(row=sep, column=1, value="New quests: type them in the yellow rows below")
    c.font = F(bold=True, color=YOU_HEAD)
    ws.row_dimensions[sep].height = 26
    new_first, new_last = sep + 1, sep + NEW_ROWS
    for r in range(new_first, new_last + 1):
        for col in range(1, ncols + 1):
            c = ws.cell(row=r, column=col)
            c.fill = fill(YOU_BG)
            c.protection = k.unlocked
            c.border = k.bottom
            c.alignment = Alignment(vertical="center", wrap_text=col in wrap,
                                    horizontal="center" if col - 1 in centre else "left")
        ws.cell(row=r, column=date_col).number_format = "ddd dd mmm"
        ws.row_dimensions[r].height = 24
    levels = '"%s"' % ",".join(IMPORTANCE)
    dv = DataValidation(type="list", formula1=levels, allow_blank=True)
    dv.promptTitle = "Supervisor's priority"
    who = name or "the sender"
    dv.prompt = ("Pick Low, Normal, High or Critical from the list (or leave it empty). "
                 "Please tell %s when you change something." % who)
    dv.errorTitle = "Priority"
    dv.error = "Please pick Low, Normal, High or Critical from the list."
    dv.showInputMessage = dv.showErrorMessage = True
    ws.add_data_validation(dv)
    dv.add("%s%d:%s%d" % (get_column_letter(P), H + 1, get_column_letter(P), new_last))
    imp = get_column_letter(imp_col)
    dv.add("%s%d:%s%d" % (imp, new_first, imp, new_last))      # Importance of a new quest
    note = DataValidation(allow_blank=True)
    note.promptTitle = "Supervisor's comments"
    note.prompt = ("Type a comment for this quest. It is only in this file, so please "
                   "tell %s when you add one." % who)
    note.showInputMessage = True
    ws.add_data_validation(note)
    note.add("%s%d:%s%d" % (get_column_letter(C), H + 1, get_column_letter(C), new_last))
    return new_last


def write_xlsx(path, data, name=""):
    """Write the report to `path` (replacing it). Raises ImportError without openpyxl and
    OSError if it can't be written (folder missing, file open in Excel, ...)."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment
    from openpyxl.formatting.rule import DataBarRule
    from openpyxl.utils import get_column_letter

    data, name = clean_text(data), clean_text(name)     # v0.23.9: titles Excel accepts
    today = data["today"]
    k = Kit(name, today)
    F, fill, head, page, title_row, lock = k.F, k.fill, k.head, k.page, k.title_row, k.lock
    bottom = k.bottom

    wb = Workbook()

    # ------------------------------------------------ Summary
    ws = wb.active
    ws.title = "Summary"
    page(ws, "Open quests report", landscape=False)
    for col, w in zip("ABCDEFGH", (3, 30, 13, 13, 13, 15, 15, 20)):
        ws.column_dimensions[col].width = w
    ws["B2"] = "Open quests report"
    ws["B2"].font = F(size=20, bold=True, color=INK)
    ws["B3"] = "%s  ·  %sfrom Questline" % (long_date(today),
                                           ("prepared by %s  ·  " % name) if name else "")
    ws["B3"].font = F(size=10, color=MUTED)
    t = data["totals"]
    kpis = [("Open quests", t["open"], GREY_BG, INK),
            ("Available now", t["available"], GREY_BG, INK),
            ("Overdue", t["overdue"], RED_BG, RED_FG),
            ("Due this week", t["week"], AMB_BG, AMB_FG),
            ("Waiting on others", t["waiting"], BLUE_BG, BLUE_FG),
            ("Done, last 30 days", t["done30"], TEAL_BG, TEAL_FG),
            ("Cancelled, last 30 days", t["cancelled30"], GREY_BG, MUTED)]
    for i, (label, val, bg, fg) in enumerate(kpis):
        v = ws.cell(row=5, column=2 + i, value=val)
        v.font = F(size=22, bold=True, color=fg)
        lab = ws.cell(row=6, column=2 + i, value=label)
        lab.font = F(size=9, color=fg)
        for c in (v, lab):
            c.fill = fill(bg)
            c.alignment = Alignment(horizontal="center", vertical="center")
    ws.row_dimensions[5].height = 36
    ws.row_dimensions[6].height = 18
    ws["B8"] = "By chapter"
    ws["B8"].font = F(size=13, bold=True, color=INK)
    for i, h in enumerate(["Chapter", "Open", "Available", "Overdue", "Due this week",
                           "Done (30 days)",
                           "Progress"]):
        c = ws.cell(row=9, column=2 + i, value=h)
        c.font = F(bold=True, color=HEAD_FG)
        c.fill = fill(HEAD_BG)
        c.alignment = Alignment(horizontal="left" if i == 0 else "center", vertical="center")
    ws.row_dimensions[9].height = 22
    r = 10
    for n, ch in enumerate(data["chapters"]):
        vals = [ch["name"], ch["open"], ch["available"], ch["overdue"], ch["week"], ch["done30"],
                ch["progress"]]
        for i, val in enumerate(vals):
            c = ws.cell(row=r, column=2 + i, value=val)
            c.border = bottom
            c.alignment = Alignment(horizontal="left" if i == 0 else "center", vertical="center")
            if n % 2:
                c.fill = fill(ZEBRA)
        if ch["overdue"]:
            ws.cell(row=r, column=5).font = F(bold=True, color=RED_FG)
        ws.cell(row=r, column=8).number_format = "0%"
        ws.row_dimensions[r].height = 20
        r += 1
    if data["chapters"]:
        ws.conditional_formatting.add(
            "H10:H%d" % (r - 1), DataBarRule(start_type="num", start_value=0, end_type="num",
                                            end_value=1, color=BAR))
    else:
        ws.cell(row=r, column=2, value="No quests in the chosen chapters.").font = F(
            italic=True, color=MUTED)
        r += 1
    r += 1
    r = day_numbers(ws, r, data["days"], today, F, fill, bottom) + 1
    lines = HOW_TO + ["•  " + tell_line(name)]
    for i, line in enumerate(lines):
        c = ws.cell(row=r + i, column=2, value=line)
        last_line = i == len(lines) - 1
        c.font = F(size=12 if i == 0 else 10, bold=i == 0 or last_line,
                   color=INK if i == 0 else (YOU_HEAD if last_line else MUTED))
        for col in range(2, 9):
            ws.cell(row=r + i, column=col).fill = fill(YOU_BG)
    lock(ws, filters=False)

    # ------------------------------------------------ Open quests
    ws = wb.create_sheet("Open quests")
    cols = [("Chapter", 22), ("Quest", 44), ("Category", 22), ("Importance", 12),
            ("Supervisor's priority ✎", 15), ("Deadline", 17), ("Days left", 10),
            ("Status", 36), ("Tasks", 8), ("Jira", 11), ("Supervisor's comments ✎", 40)]
    P, C = 5, 11                                   # the supervisor's two columns (1-based)
    centre = (3, 4, 5, 6, 8, 9)
    H = 3                                          # header row
    page(ws, "Open quests", title_rows="%d:%d" % (H, H))
    title_row(ws, "Open quests", len(cols))
    hint = ws.cell(row=2, column=1, value=(
        "✎ The yellow columns and the yellow rows at the bottom are for your changes; "
        "everything else is locked.  Use the ▾ arrows to filter.  " + tell_line(name)))
    hint.font = F(size=10, italic=True, color=YOU_HEAD)
    ws.row_dimensions[2].height = 20
    head(ws, H, cols, centre=centre, mine=(P - 1, C - 1))
    imp_font = {"Critical": F(bold=True, color=RED_FG), "High": F(bold=True, color=AMB_FG),
                "Normal": F(color=INK), "Low": F(color=MUTED)}
    rows = data["open"]
    for n, q in enumerate(rows):
        r = H + 1 + n
        if q["state"] == "overdue" and q["days"] is not None and q["days"] < 0:
            left = "%d late" % -q["days"]
        elif q["state"] == "overdue":
            left = "late"
        elif q["days"] == 0:
            left = "today"
        else:
            left = q["days"]
        due = q["due"]
        if due and q["due_time"]:
            h, m = (int(x) for x in q["due_time"].split(":"))
            due = datetime.datetime.combine(due, datetime.time(h, m))
        vals = [q["chapter"], q["title"], q["category"], q["importance"], None, due, left,
                q["status"], q["tasks"], q["jira"], None]
        for i, val in enumerate(vals):
            c = ws.cell(row=r, column=i + 1, value=val)
            c.alignment = Alignment(vertical="center", wrap_text=i in (1, 7, 10),
                                    horizontal="center" if i in centre else "left")
            c.border = bottom
            if n % 2:
                c.fill = fill(ZEBRA)
        ws.cell(row=r, column=6).number_format = ("ddd dd mmm hh:mm" if q["due_time"]
                                                  else "ddd dd mmm")
        tag = light(q["cat_color"])
        if tag:
            ws.cell(row=r, column=3).fill = fill(tag)
        ws.cell(row=r, column=4).font = imp_font.get(q["importance"], F())
        if q["state"] == "overdue":
            bg, fg = RED_BG, RED_FG
        elif q["state"] in ("today", "soon"):
            bg, fg = AMB_BG, AMB_FG
        else:
            bg = fg = None
        if bg:
            for col in (6, 7):
                ws.cell(row=r, column=col).fill = fill(bg)
                ws.cell(row=r, column=col).font = F(bold=True, color=fg)
        if q["blocked"]:
            ws.cell(row=r, column=8).font = F(color=MUTED, italic=True)
        elif q["waiting"]:
            ws.cell(row=r, column=8).font = F(color=BLUE_FG)
        if q["jira_url"]:
            c = ws.cell(row=r, column=10)
            c.hyperlink = q["jira_url"]
            c.font = F(color=BLUE_FG, underline="single", bold=True)
        ws.row_dimensions[r].height = 30
    last = H + len(rows)
    supervisor_cells(k, ws, H, last, len(cols), P, C, centre, wrap=(2, 8, C), date_col=6,
                     imp_col=4, name=name)
    ws.freeze_panes = "C%d" % (H + 1)
    ws.auto_filter.ref = "A%d:%s%d" % (H, get_column_letter(len(cols)), max(last, H + 1))
    lock(ws)

    # ------------------------------------------------ Done (30 days)
    ws = wb.create_sheet("Done (30 days)")
    dcols = [("Closed on", 14), ("Chapter", 24), ("Quest", 44), ("Category", 24), ("Result", 50)]
    page(ws, "Done in the last %d days" % DONE_DAYS, title_rows="%d:%d" % (H, H))
    title_row(ws, "Done in the last %d days" % DONE_DAYS, len(dcols))
    head(ws, H, dcols, bg=DONE_HEAD, centre=(0,))
    for n, q in enumerate(data["done"]):
        r = H + 1 + n
        for i, val in enumerate([q["date"], q["chapter"], q["title"], q["category"],
                                 q.get("result", "")]):
            c = ws.cell(row=r, column=i + 1, value=val)
            c.border = bottom
            c.alignment = Alignment(vertical="center", wrap_text=i in (2, 4),
                                    horizontal="center" if i == 0 else "left")
            if n % 2:
                c.fill = fill(ZEBRA)
        ws.cell(row=r, column=1).number_format = "ddd dd mmm"
        tag = light(q["cat_color"])
        if tag:
            ws.cell(row=r, column=4).fill = fill(tag)
        ws.row_dimensions[r].height = 20 if not q.get("result") else 30
    if not data["done"]:
        ws.cell(row=H + 1, column=1, value="Nothing closed in the last %d days." % DONE_DAYS
                ).font = F(italic=True, color=MUTED)
    ws.freeze_panes = "A%d" % (H + 1)
    ws.auto_filter.ref = "A%d:E%d" % (H, H + max(len(data["done"]), 1))
    lock(ws)

    wb.active = 1                    # opens on "Open quests"
    for sheet in wb.worksheets:
        sheet.sheet_view.tabSelected = sheet is wb.worksheets[1]
    wb.properties.creator = "Questline"
    wb.properties.title = "Open quests report"
    return save_book(wb, path)


CELL_MAX = 32767                    # Excel's limit for one cell


def clean_text(value):
    """v0.23.9: every text in the report's data without the control characters openpyxl
    refuses (a pasted one made the whole report fail), and no longer than a cell holds."""
    from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
    if isinstance(value, str):
        return ILLEGAL_CHARACTERS_RE.sub("", value)[:CELL_MAX]
    if isinstance(value, dict):
        return {k: clean_text(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return type(value)(clean_text(v) for v in value)
    return value


def safe_cells(wb):
    """v0.23.9: a title like "= check totals" stays text; openpyxl would write it as a broken
    formula (Excel then "repairs" the file). The reports have no real formulas."""
    for ws in wb.worksheets:
        for row in ws.iter_rows():
            for c in row:
                if isinstance(c.value, str) and c.value.startswith("="):
                    c.data_type = "s"


def save_book(wb, path):
    """Write the workbook under a temporary name, then put it in place: never a half-written
    file under the real name, and no .tmp file left behind when it fails (v0.23.9)."""
    safe_cells(wb)
    tmp = path + ".tmp"
    try:
        wb.save(tmp)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise
    return path


def export(store, folder, name="", skip=(), now=None):
    """Write today's report into `folder`; returns the file path."""
    now = now or datetime.datetime.now()
    if not folder or not os.path.isdir(folder):
        raise OSError("The folder isn't available: %s" % (folder or "(none chosen)"))
    path = os.path.join(folder, file_name(now.date()))
    return write_xlsx(path, collect(store, skip, now), name)
