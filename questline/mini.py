"""The always-on-top mini window: the next quests to do, a quick-add box, tick to complete.

It shares the main window's Store and undo history, so every change made here
is saved, undoable (Ctrl+Z) and shows up on the map at once."""
from PySide6.QtCore import Qt, QTimer, QPointF, QRectF
from PySide6.QtGui import (QKeySequence, QShortcut, QGuiApplication, QPainter, QFontMetrics,
                           QFontMetricsF, QColor)
from PySide6.QtWidgets import (QWidget, QFrame, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
                               QLineEdit, QCheckBox, QSizeGrip, QMenu, QScrollArea, QSizePolicy,
                               QButtonGroup)

from . import parts
from .parts_ui import name_mini, name_row
from .config import IMPORTANCE, MINI_ROW_CHOICES, MINI_OPACITY_CHOICES, JIRA_SUFFIX
from .settings import fit_on_screen
from .store import sent_away
from .textfit import wrap, suffix_x
from .theme import MUTED, BLUE, RED, TEAL, DUE_TEXT_COLOR, IMPORTANCE_STYLE, DUE_TINT, JIRA

DEFAULT_SIZE = (330, 420)
DONE_SHOWN = 5          # newest "done today" rows shown before "+ N earlier"


class ElideLabel(QLabel):
    """Label that wraps onto at most `max_lines` lines and ends with "..." instead of growing.
    Long words (part numbers) are broken rather than cut off. Uses the same rules as map cards."""

    def __init__(self, text="", parent=None, max_lines=1, suffix="", on_suffix=None):
        super().__init__(parent)
        self.full = text
        self.max_lines = max_lines
        self.suffix = suffix            # e.g. "| J", drawn after the text in the Jira colour
        self.on_suffix = on_suffix      # called on Ctrl+click on the suffix
        self.suffix_hot = False
        self.setToolTip(text)
        self.setMinimumWidth(20)
        if suffix:
            self.setMouseTracking(True)
        if max_lines > 1:
            sp = self.sizePolicy()
            sp.setHeightForWidth(True)
            self.setSizePolicy(sp)

    def lines_for(self, width):
        fm = QFontMetricsF(self.font())
        lines, _ = wrap(self.full, fm, max(10, width), self.max_lines, self.suffix)
        return lines or [""], fm.lineSpacing()

    def over_suffix(self, pos):
        area = self.suffix_area()
        return area is not None and area.contains(QPointF(pos))

    def mouseMoveEvent(self, ev):
        if self.suffix:
            hot = bool(ev.modifiers() & Qt.KeyboardModifier.ControlModifier) and self.over_suffix(ev.position())
            if hot != self.suffix_hot:
                self.suffix_hot = hot
                self.setCursor(Qt.CursorShape.PointingHandCursor if hot else Qt.CursorShape.ArrowCursor)
                self.update()
        super().mouseMoveEvent(ev)

    def leaveEvent(self, ev):
        if self.suffix_hot:
            self.suffix_hot = False
            self.unsetCursor()
            self.update()
        super().leaveEvent(ev)

    def mousePressEvent(self, ev):
        if (self.on_suffix and ev.button() == Qt.MouseButton.LeftButton
                and ev.modifiers() & Qt.KeyboardModifier.ControlModifier
                and self.over_suffix(ev.position())):
            ev.accept()
            QTimer.singleShot(0, self.on_suffix)
            return
        super().mousePressEvent(ev)

    def hasHeightForWidth(self):
        return self.max_lines > 1

    def heightForWidth(self, w):
        lines, lh = self.lines_for(w)
        return int(lh * len(lines)) + 2

    def paintEvent(self, ev):
        p = QPainter(self)
        p.setFont(self.font())
        p.setPen(self.palette().color(self.foregroundRole()))
        lines, lh = self.lines_for(self.width())
        y = (self.height() - lh * len(lines)) / 2
        for line in lines:
            p.drawText(QRectF(0, y, self.width(), lh),
                       int(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft), line)
            y += lh
        if self.suffix:                     # "| J" right after the last line
            f = self.font()
            f.setUnderline(self.suffix_hot)
            p.setFont(f)
            p.setPen(QColor(JIRA))
            p.drawText(self.suffix_area().adjusted(3, 0, 0, 0),
                       int(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft), self.suffix)

    def suffix_area(self):
        """Where "| J" is drawn (and can be Ctrl+clicked), in label coordinates."""
        if not self.suffix:
            return None
        lines, lh = self.lines_for(self.width())
        fm = QFontMetricsF(self.font())
        top = (self.height() - lh * len(lines)) / 2 + lh * (len(lines) - 1)
        x = suffix_x(fm, lines[-1])
        return QRectF(x - 3, top, fm.horizontalAdvance(self.suffix) + 6, lh)

    def sizeHint(self):
        sh = super().sizeHint()
        sh.setHeight(self.heightForWidth(max(self.width(), 200)) if self.max_lines > 1
                     else QFontMetrics(self.font()).height() + 2)
        return sh

    def minimumSizeHint(self):
        sh = super().minimumSizeHint()
        sh.setWidth(20)
        sh.setHeight(QFontMetrics(self.font()).height() + 2)
        return sh


class MiniRow(QFrame):
    def __init__(self, mini, qid):
        super().__init__()
        self.mini, self.qid = mini, qid
        st = mini.store
        q = st.quests[qid]
        self.setObjectName("miniRow")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        h = QHBoxLayout(self)
        h.setContentsMargins(8, 5, 8, 5)
        h.setSpacing(8)
        self.check = QCheckBox()
        self.check.setToolTip("Complete this quest")
        self.check.setCursor(Qt.CursorShape.ArrowCursor)
        self.check.clicked.connect(self.on_check)
        h.addWidget(self.check, 0, Qt.AlignmentFlag.AlignTop)

        mid = QVBoxLayout()
        mid.setSpacing(1)
        self.title = ElideLabel(q["title"], max_lines=2,     # long names wrap to a 2nd line
                                suffix=JIRA_SUFFIX if q["jira"] else "",
                                on_suffix=lambda: mini.main.open_jira(qid))
        tint = DUE_TINT.get(st.due_state(qid))
        if tint:                                # deadline colours the whole row, like map cards
            self.setStyleSheet("#miniRow { background:%s; }" % tint)
        self.title.setStyleSheet("font-weight:600;")
        mid.addWidget(self.title)
        ch = st.chapter(q["chapter"])
        bits = []
        mark, mark_col = IMPORTANCE_STYLE[q["importance"]]
        if q["importance"] >= 2:
            bits.append("<span style='color:%s'><b>%s</b></span>" % (mark_col, mark))
        bits.append(ch["name"] if ch else "")
        if q["kind"] == "side":
            bits.append("side quest")
        if q["waiting"]:
            bits.append("<span style='color:%s'>waiting%s</span>"
                        % (BLUE, (" on " + q["waiting_on"]) if q["waiting_on"] else ""))
        sub = QLabel("  ·  ".join(b for b in bits if b))
        sub.setObjectName("muted")
        sub.setStyleSheet("font-size:11px;")
        # never let a long chapter name make the row wider than the window: clip instead
        sub.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        sub.setMinimumWidth(1)
        mid.addWidget(sub)
        h.addLayout(mid, 1)

        state = st.due_state(qid)
        self.due = QLabel(st.due_label(qid) if q["due"] else "")
        self.due.setStyleSheet("font-size:11px; font-weight:600; color:%s;" % DUE_TEXT_COLOR[state])
        h.addWidget(self.due, 0, Qt.AlignmentFlag.AlignTop)

        tip = [q["title"], st.due_long(qid), "Importance: " + IMPORTANCE[q["importance"]],
               "Chapter: " + (ch["name"] if ch else "-")]
        if q["jira"]:
            tip.append(("Jira: " + q["jira_url"] + "   (Ctrl+click | J to open)") if q["jira_url"]
                       else "Jira task, no link yet (Ctrl+click | J to add one)")
        if q["desc"].strip():
            tip.append("")
            tip.append(q["desc"].strip()[:300])
        tip.append("")
        tip.append("Double-click to open it in the main window")
        self.setToolTip("\n".join(tip))
        name_row(self, self.check, self.due if q["due"] else None)

    def on_check(self, checked):
        if checked:     # defer: completing rebuilds the list, which deletes this row
            QTimer.singleShot(0, lambda: self.mini.complete(self.qid))

    def mouseDoubleClickEvent(self, ev):
        self.mini.main.open_quest(self.qid)


class DoneRow(QFrame):
    """A quest completed today: ticked box (untick = reopen), title, time completed."""

    def __init__(self, mini, qid):
        super().__init__()
        self.mini, self.qid = mini, qid
        q = mini.store.quests[qid]
        self.setObjectName("doneRow")
        h = QHBoxLayout(self)
        h.setContentsMargins(8, 3, 8, 3)
        h.setSpacing(8)
        self.check = QCheckBox()
        self.check.setChecked(True)
        self.check.setToolTip("Untick to reopen this quest")
        self.check.clicked.connect(self.on_check)
        h.addWidget(self.check)
        self.title = ElideLabel(q["title"])
        self.title.setStyleSheet("color:%s;" % TEAL)
        h.addWidget(self.title, 1)
        when = QLabel(q["done_at"][11:16])         # "YYYY-MM-DDTHH:MM:SS" -> "HH:MM"
        when.setObjectName("muted")
        when.setStyleSheet("font-size:11px;")
        h.addWidget(when)
        self.setToolTip('Completed at %s.  Untick to reopen.  Double-click to open on the map.'
                        % q["done_at"][11:16])

    def on_check(self, checked):
        if not checked:
            QTimer.singleShot(0, lambda: self.mini.reopen(self.qid))

    def mouseDoubleClickEvent(self, ev):
        self.mini.main.open_quest(self.qid)


class MiniWindow(QWidget):
    def __init__(self, main):
        # No parent on purpose: a child window would vanish when the main window is minimised.
        super().__init__(None, Qt.WindowType.Window | Qt.WindowType.Tool
                         | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint)
        self.main, self.store, self.settings = main, main.store, main.settings
        self.setObjectName("mini")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setWindowTitle("Questline - Mini window")
        self.setMinimumSize(240, 150)
        self._drag = None
        self._quitting = False
        self._wheel = 0                 # accumulated wheel delta (touchpads send small steps)
        self.page = 0                   # current page of the to-do list (0-based)
        self.pages = 1
        self.show_all_done = False      # "+ N earlier" clicked
        self.todo_box = None            # eventFilter can run while build() is still creating widgets
        self.rows = []
        self.build()
        self.save_timer = QTimer(self)      # position/size are saved shortly after moving
        self.save_timer.setSingleShot(True)
        self.save_timer.setInterval(500)
        self.save_timer.timeout.connect(self.save_geometry)
        self.toast_timer = QTimer(self)
        self.toast_timer.setSingleShot(True)
        self.toast_timer.timeout.connect(lambda: self.toast.setText(""))
        self.setWindowOpacity(self.settings.get("mini_opacity") / 100.0)
        self.place()

    # ---- building
    def build(self):
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)

        self.head = QFrame()
        self.head.setObjectName("miniHead")
        self.head.setCursor(Qt.CursorShape.SizeAllCursor)
        self.head.setToolTip("Drag to move.  Right-click for options.")
        hh = QHBoxLayout(self.head)
        hh.setContentsMargins(12, 6, 6, 6)
        hh.setSpacing(6)
        t = QLabel("Next quests")
        t.setStyleSheet("font-weight:700;")
        self.count = QLabel("")
        self.count.setObjectName("muted")
        self.count.setStyleSheet("font-size:11px;")
        b_main = QPushButton("Main")
        b_main.setObjectName("miniBtn")
        b_main.setToolTip("Show the main window")
        b_main.clicked.connect(self.main.bring_to_front)
        b_close = QPushButton("×")
        b_close.setObjectName("miniBtn")
        b_close.setToolTip("Hide the mini window  (Ctrl+M)")
        b_close.clicked.connect(self.main.toggle_mini)
        self.hide_wait = QCheckBox("Hide waiting")
        self.hide_wait.setObjectName("miniTick")
        self.hide_wait.setToolTip("Leave out quests that need input from someone else "
                                  "(the count shows how many are hidden)")
        self.hide_wait.setChecked(self.settings.get("mini_hide_waiting"))
        self.hide_wait.toggled.connect(lambda on: self.set_option("mini_hide_waiting", bool(on)))
        self.hide_sent = QCheckBox("Hide sent")
        self.hide_sent.setObjectName("miniTick")
        self.hide_sent.setToolTip("Leave out quests you sent to a teammate "
                                  "(the count shows how many are hidden)")
        self.hide_sent.setChecked(self.settings.get("mini_hide_sent"))
        self.hide_sent.toggled.connect(lambda on: self.set_option("mini_hide_sent", bool(on)))
        for w in (t, self.count):
            hh.addWidget(w)
        hh.addStretch(1)
        hh.addWidget(b_main)
        hh.addWidget(b_close)
        for w in (self.head, t, self.count):
            w.installEventFilter(self)
        v.addWidget(self.head)

        body = QVBoxLayout()
        body.setContentsMargins(10, 8, 10, 4)
        body.setSpacing(6)
        trow = QHBoxLayout()                    # All | Focus
        trow.setSpacing(4)
        self.tab_all = QPushButton("All")
        self.tab_all.setToolTip("Every quest you can do right now")
        self.tab_focus = QPushButton("Focus")
        self.tab_focus.setToolTip("Only today's focus quests (pick them with the 🎯 button in the main window)")
        tabs = QButtonGroup(self)
        for b, key in ((self.tab_all, "all"), (self.tab_focus, "focus")):
            b.setObjectName("miniTab")
            b.setCheckable(True)
            tabs.addButton(b)
            b.clicked.connect(lambda _=False, key=key: self.set_tab(key))
            trow.addWidget(b)
        tabs.setExclusive(True)
        (self.tab_focus if self.settings.get("mini_tab") == "focus" else self.tab_all).setChecked(True)
        trow.addStretch(1)
        body.addLayout(trow)
        self.quick = QLineEdit()
        self.quick.setPlaceholderText("Quick add to Loose quests... (Enter)")
        self.quick.returnPressed.connect(self.quick_add)
        body.addWidget(self.quick)
        self.tick_row = QWidget()           # the two ticks under the box (v0.23.2: room to type)
        trow = QHBoxLayout(self.tick_row)
        trow.setContentsMargins(2, 0, 0, 0)
        trow.setSpacing(14)
        trow.addWidget(self.hide_wait)
        trow.addWidget(self.hide_sent)
        trow.addStretch(1)
        body.addWidget(self.tick_row)

        self.list_host = QWidget()
        lh = QVBoxLayout(self.list_host)
        lh.setContentsMargins(0, 0, 0, 0)
        lh.setSpacing(3)
        self.todo_box = QWidget()               # one page of quests to do
        self.list_layout = QVBoxLayout(self.todo_box)
        self.list_layout.setContentsMargins(0, 0, 0, 0)
        self.list_layout.setSpacing(3)
        self.todo_box.installEventFilter(self)  # mouse wheel here flips pages
        lh.addWidget(self.todo_box)

        pager = QHBoxLayout()                   # ‹  2 / 3  ›
        pager.setContentsMargins(0, 2, 0, 2)
        self.btn_prev = QPushButton("‹")
        self.btn_next = QPushButton("›")
        for b, tip in ((self.btn_prev, "Previous page  (PgUp / wheel up)"),
                       (self.btn_next, "Next page  (PgDn / wheel down)")):
            b.setObjectName("pageBtn")
            b.setToolTip(tip)
            b.setFixedWidth(34)
        self.btn_prev.clicked.connect(lambda: self.go_page(self.page - 1))
        self.btn_next.clicked.connect(lambda: self.go_page(self.page + 1))
        self.page_label = QLabel("")
        self.page_label.setObjectName("muted")
        self.page_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.page_label.setStyleSheet("font-size:11px;")
        pager.addStretch(1)
        pager.addWidget(self.btn_prev)
        pager.addWidget(self.page_label)
        pager.addWidget(self.btn_next)
        pager.addStretch(1)
        self.pager = QWidget()
        self.pager.setLayout(pager)
        lh.addWidget(self.pager)

        self.done_head = QPushButton("")        # "Done today (3)" - click to fold
        self.done_head.setObjectName("doneHead")
        self.done_head.setToolTip("Click to fold / unfold.  Right-click the window to hide this section.")
        self.done_head.clicked.connect(self.toggle_done_fold)
        lh.addWidget(self.done_head)
        self.done_box = QWidget()
        self.done_layout = QVBoxLayout(self.done_box)
        self.done_layout.setContentsMargins(0, 0, 0, 0)
        self.done_layout.setSpacing(2)
        lh.addWidget(self.done_box)
        lh.addStretch(1)

        self.area = QScrollArea()
        self.area.setWidgetResizable(True)
        self.area.setFrameShape(QFrame.Shape.NoFrame)
        self.area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.area.setWidget(self.list_host)
        body.addWidget(self.area, 1)
        v.addLayout(body, 1)

        foot = QHBoxLayout()
        foot.setContentsMargins(12, 0, 2, 2)
        self.toast = QLabel("")
        self.toast.setStyleSheet("font-size:11px; color:%s;" % MUTED)
        foot.addWidget(self.toast, 1)
        foot.addWidget(QSizeGrip(self), 0, Qt.AlignmentFlag.AlignBottom | Qt.AlignmentFlag.AlignRight)
        v.addLayout(foot)

        for seq, fn in (("Ctrl+Z", self.main.undo), ("Ctrl+Y", self.main.redo),
                        ("Ctrl+Shift+Z", self.main.redo), ("Ctrl+M", self.main.toggle_mini),
                        ("Ctrl+N", self.quick.setFocus),
                        ("PgDown", lambda: self.go_page(self.page + 1)),
                        ("PgUp", lambda: self.go_page(self.page - 1))):
            QShortcut(QKeySequence(seq), self).activated.connect(fn)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(lambda pos: self.options_menu(self.mapToGlobal(pos)))
        name_mini(self)                         # part names (Phase 14)

    # ---- content
    def refresh(self):
        if not self.isVisible():
            return
        for r in self.rows:
            r.hide()
            r.deleteLater()
        self.rows = []
        focus_tab = self.settings.get("mini_tab") == "focus"
        f_done, f_total = self.store.focus_progress()
        self.tab_focus.setText("Focus %d/%d" % (f_done, f_total) if f_total else "Focus")
        self.hide_sent.setVisible(not focus_tab)   # v0.24.1: Hide waiting works on Focus too
        self.quick.setPlaceholderText("Quick add to Loose quests + today's focus... (Enter)"
                                      if focus_tab else "Quick add to Loose quests... (Enter)")
        if focus_tab:
            self.refresh_focus(f_done, f_total)
            return
        ids = self.store.next_quests()
        hidden = 0
        if self.settings.get("mini_hide_waiting"):
            keep = [qid for qid in ids if not self.store.quests[qid]["waiting"]]
            hidden, ids = len(ids) - len(keep), keep
        if self.settings.get("mini_hide_sent"):
            keep = [qid for qid in ids if not sent_away(self.store.quests[qid])]
            hidden, ids = hidden + len(ids) - len(keep), keep
        size = self.settings.get("mini_rows")
        late = sum(1 for qid in ids if self.store.due_state(qid) == "overdue")
        self.count.setText("%d to do" % len(ids) + (
            "  <span style='color:%s'>· %d overdue</span>" % (RED, late) if late else "") + (
            "  <span style='color:%s'>· %d hidden</span>" % (BLUE, hidden) if hidden else ""))
        self.count.setToolTip(parts.tip("quest_count", "%d hidden (waiting for someone else, "
                                        "or sent to a teammate)" % hidden if hidden else None))

        # --- one page of quests to do
        self.pages = max(1, (len(ids) + size - 1) // size)
        self.page = min(max(self.page, 0), self.pages - 1)     # keep the page, but never past the end
        if not ids:
            empty = QLabel("Only quests waiting for someone else are left (hidden)." if hidden
                           else "All clear - nothing is available right now.")
            empty.setObjectName("muted")
            empty.setWordWrap(True)
            empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.add_row(self.list_layout, empty)
        for qid in ids[self.page * size:(self.page + 1) * size]:
            self.add_row(self.list_layout, MiniRow(self, qid))
        self.pager.setVisible(self.pages > 1)
        self.page_label.setText("%d / %d" % (self.page + 1, self.pages))
        self.btn_prev.setEnabled(self.page > 0)
        self.btn_next.setEnabled(self.page < self.pages - 1)

        # --- done today
        show_done = self.settings.get("mini_show_done")
        done = self.store.done_today() if show_done else []
        folded = self.settings.get("mini_done_folded")
        self.done_head.setVisible(show_done)
        self.done_head.setText("%s  Done today (%d)" % ("▸" if folded else "▾", len(done)))
        self.done_box.setVisible(show_done and not folded)
        if show_done and not folded:
            limit = len(done) if self.show_all_done else DONE_SHOWN
            if not done:
                none = QLabel("Nothing completed yet today.")
                none.setObjectName("muted")
                none.setWordWrap(True)
                none.setStyleSheet("font-size:11px; padding:2px 8px;")
                self.add_row(self.done_layout, none)
            for qid in done[:limit]:
                self.add_row(self.done_layout, DoneRow(self, qid))
            if len(done) > limit:
                more = QPushButton("+ %d earlier" % (len(done) - limit))
                more.setObjectName("linkBtn")
                more.clicked.connect(self.expand_done)
                self.add_row(self.done_layout, more)

    def refresh_focus(self, done, total):
        """Focus tab: today's picks in the order picked; finished ones stay, ticked and dimmed."""
        st = self.store
        ids = [qid for qid in st.focus_ids() if not st.quests[qid]["cancelled"]]
        open_ = [qid for qid in ids if not st.quests[qid]["done"]]
        hidden = 0
        if self.settings.get("mini_hide_waiting"):      # v0.24.1: same tick as the All tab
            keep = [qid for qid in open_ if not st.quests[qid]["waiting"]]
            hidden, open_ = len(open_) - len(keep), keep
        items = [(qid, False) for qid in open_] + [(qid, True) for qid in ids if st.quests[qid]["done"]]
        self.count.setText(("Focus: %d of %d done" % (done, total) if total else "No focus yet") + (
            "  <span style='color:%s'>· %d hidden</span>" % (BLUE, hidden) if hidden else ""))
        self.count.setToolTip(parts.tip("quest_count", "Today's focus quests: done / picked" + (
            ", %d waiting for someone else hidden" % hidden if hidden else "")))
        size = self.settings.get("mini_rows")
        self.pages = max(1, (len(items) + size - 1) // size)
        self.page = min(max(self.page, 0), self.pages - 1)
        if not items:
            empty = QLabel("No focus quests picked for today.")
            empty.setObjectName("muted")
            empty.setWordWrap(True)
            empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.add_row(self.list_layout, empty)
            pick = QPushButton("🎯 Pick today's focus")
            pick.clicked.connect(lambda: self.main.open_focus())
            self.add_row(self.list_layout, pick)
        elif not open_ and hidden:
            rest = QLabel("Only quests waiting for someone else are left (hidden).")
            rest.setObjectName("muted")
            rest.setWordWrap(True)
            self.add_row(self.list_layout, rest)
        elif not open_:
            yay = QLabel("All focus quests done. Nice work!")
            yay.setStyleSheet("color:%s; font-weight:600; padding:4px 8px;" % TEAL)
            yay.setWordWrap(True)
            self.add_row(self.list_layout, yay)
        for qid, is_done in items[self.page * size:(self.page + 1) * size]:
            self.add_row(self.list_layout, DoneRow(self, qid) if is_done else MiniRow(self, qid))
        self.pager.setVisible(self.pages > 1)
        self.page_label.setText("%d / %d" % (self.page + 1, self.pages))
        self.btn_prev.setEnabled(self.page > 0)
        self.btn_next.setEnabled(self.page < self.pages - 1)
        self.done_head.setVisible(False)        # the tab already shows what got done
        self.done_box.setVisible(False)

    def set_tab(self, key):
        if self.settings.get("mini_tab") != key:
            self.page = 0
        (self.tab_focus if key == "focus" else self.tab_all).setChecked(True)
        self.set_option("mini_tab", key)

    def add_row(self, layout, widget):
        layout.addWidget(widget)
        self.rows.append(widget)

    def go_page(self, page):
        if 0 <= page < self.pages and page != self.page:
            self.page = page
            self.refresh()

    def toggle_done_fold(self):
        self.set_option("mini_done_folded", not self.settings.get("mini_done_folded"))

    def expand_done(self):
        self.show_all_done = True
        self.refresh()

    def reopen(self, qid):
        q = self.store.quests.get(qid)
        if q is None or not q["done"]:
            self.refresh()
            return
        self.main.set_done(qid, False)
        self.show_toast('Reopened: "%s"' % q["title"])

    def complete(self, qid):
        q = self.store.quests.get(qid)
        if q is None or q["done"] or q["cancelled"]:
            self.refresh()
            return
        if self.main.set_done(qid, True) is False:     # v0.24.3: asked, and not finished
            self.refresh()
            return
        self.show_toast('Done: "%s"  (Ctrl+Z to undo)' % q["title"])

    def quick_add(self):
        t = self.quick.text().strip()
        if not t:
            return
        qid = self.store.add_to_loose(t)
        focus_tab = self.settings.get("mini_tab") == "focus"
        if focus_tab:
            self.store.add_to_focus(qid)
        self.quick.clear()
        self.main.schedule_refresh()
        self.show_toast("Added to Loose quests and today's focus" if focus_tab
                        else "Added to Loose quests")

    def show_toast(self, text):
        fm = QFontMetrics(self.toast.font())
        self.toast.setText(fm.elidedText(text, Qt.TextElideMode.ElideRight, max(60, self.toast.width())))
        self.toast_timer.start(4000)

    # ---- options
    def options_menu(self, gpos):
        m = QMenu(self)
        rows = m.addMenu("Rows shown")
        for n in MINI_ROW_CHOICES:
            a = rows.addAction(str(n))
            a.setCheckable(True)
            a.setChecked(n == self.settings.get("mini_rows"))
            a.triggered.connect(lambda _=False, n=n: self.set_option("mini_rows", n))
        op = m.addMenu("Opacity")
        for n in MINI_OPACITY_CHOICES:
            a = op.addAction("%d%%" % n)
            a.setCheckable(True)
            a.setChecked(n == self.settings.get("mini_opacity"))
            a.triggered.connect(lambda _=False, n=n: self.set_option("mini_opacity", n))
        a = m.addAction('Show "Done today"')
        a.setCheckable(True)
        a.setChecked(self.settings.get("mini_show_done"))
        a.triggered.connect(lambda checked: self.set_option("mini_show_done", checked))
        a = m.addAction("Start in mini mode")
        a.setCheckable(True)
        a.setChecked(self.settings.get("start_in_mini"))
        a.setToolTip("Next time Questline starts, open only this window (main window minimised)")
        a.triggered.connect(lambda checked: self.set_option("start_in_mini", checked))
        m.addSeparator()
        m.addAction("Show main window", self.main.bring_to_front)
        m.addAction("Hide mini window  (Ctrl+M)", self.main.toggle_mini)
        m.exec(gpos)

    def set_option(self, key, value):
        self.settings.set(key, value)
        self.settings.save()
        if key == "mini_opacity":
            self.setWindowOpacity(value / 100.0)
        else:
            self.refresh()

    # ---- position / size
    def screen_areas(self):
        return [tuple(s.availableGeometry().getRect()) for s in QGuiApplication.screens()] or [(0, 0, 1280, 800)]

    def place(self):
        g = self.settings.get("mini_geometry")
        areas = self.screen_areas()
        if g:
            x, y, w, h = fit_on_screen(tuple(g), areas)
        else:                               # first time: top-right of the main screen
            sx, sy, sw, sh = areas[0]
            w, h = DEFAULT_SIZE
            x, y = sx + sw - w - 20, sy + 60
        self.setGeometry(x, y, w, h)

    def save_geometry(self):
        g = self.geometry()
        self.settings.set("mini_geometry", [g.x(), g.y(), g.width(), g.height()])
        self.settings.save()

    def moveEvent(self, ev):
        super().moveEvent(ev)
        self.save_timer.start()

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        self.save_timer.start()

    def showEvent(self, ev):
        super().showEvent(ev)
        QTimer.singleShot(0, self.refresh)

    def closeEvent(self, ev):
        if self._quitting:
            super().closeEvent(ev)
            return
        ev.ignore()                         # Alt+F4 on the mini window just hides it
        self.main.toggle_mini()

    def close_for_quit(self):
        if self.save_timer.isActive():
            self.save_timer.stop()
            self.save_geometry()
        self._quitting = True
        self.close()

    # ---- dragging the frameless window by its header
    def eventFilter(self, obj, ev):
        t = ev.type()
        if obj is self.todo_box:
            if t == ev.Type.Wheel and self.pages > 1:       # wheel over the to-do list = pages
                self._wheel += ev.angleDelta().y()
                if abs(self._wheel) >= 120:
                    self.go_page(self.page + (1 if self._wheel < 0 else -1))
                    self._wheel = 0
                return True
            return False
        if t == ev.Type.MouseButtonPress and ev.button() == Qt.MouseButton.LeftButton:
            handle = self.windowHandle()
            if handle is not None and handle.startSystemMove():    # native move (snaps, multi-monitor)
                return True
            self._drag = ev.globalPosition().toPoint() - self.frameGeometry().topLeft()
            return True
        if t == ev.Type.MouseMove and self._drag is not None:
            self.move(ev.globalPosition().toPoint() - self._drag)
            return True
        if t == ev.Type.MouseButtonRelease:
            self._drag = None
        if t == ev.Type.MouseButtonDblClick:
            self.main.bring_to_front()
            return True
        return super().eventFilter(obj, ev)
