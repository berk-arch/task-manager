"""The always-on-top mini window: the next quests to do, a quick-add box, tick to complete.

It shares the main window's Store and undo history, so every change made here
is saved, undoable (Ctrl+Z) and shows up on the map at once."""
from PySide6.QtCore import Qt, QTimer, QPoint
from PySide6.QtGui import QKeySequence, QShortcut, QGuiApplication, QPainter, QFontMetrics
from PySide6.QtWidgets import (QWidget, QFrame, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
                               QLineEdit, QCheckBox, QSizeGrip, QMenu, QScrollArea)

from .config import INBOX, IMPORTANCE, MINI_ROW_CHOICES, MINI_OPACITY_CHOICES
from .settings import fit_on_screen
from .theme import MUTED, BLUE, RED, DUE_TEXT_COLOR, IMPORTANCE_STYLE

DEFAULT_SIZE = (330, 380)


class ElideLabel(QLabel):
    """Single-line label that shortens its text with '...' instead of growing."""

    def __init__(self, text="", parent=None):
        super().__init__(parent)
        self.full = text
        self.setToolTip(text)
        self.setMinimumWidth(20)

    def paintEvent(self, ev):
        p = QPainter(self)
        p.setFont(self.font())
        p.setPen(self.palette().color(self.foregroundRole()))
        text = QFontMetrics(self.font()).elidedText(self.full, Qt.TextElideMode.ElideRight, self.width())
        p.drawText(self.rect(), int(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft), text)

    def sizeHint(self):
        sh = super().sizeHint()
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
        self.title = ElideLabel(q["title"])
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
        mid.addWidget(sub)
        h.addLayout(mid, 1)

        state = st.due_state(qid)
        self.due = QLabel(st.due_label(qid) if q["due"] else "")
        self.due.setStyleSheet("font-size:11px; font-weight:600; color:%s;" % DUE_TEXT_COLOR[state])
        h.addWidget(self.due, 0, Qt.AlignmentFlag.AlignTop)

        tip = [q["title"], st.due_long(qid), "Importance: " + IMPORTANCE[q["importance"]],
               "Chapter: " + (ch["name"] if ch else "-")]
        if q["desc"].strip():
            tip.append("")
            tip.append(q["desc"].strip()[:300])
        tip.append("")
        tip.append("Double-click to open it in the main window")
        self.setToolTip("\n".join(tip))

    def on_check(self, checked):
        if checked:     # defer: completing rebuilds the list, which deletes this row
            QTimer.singleShot(0, lambda: self.mini.complete(self.qid))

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
        self.setWindowTitle("Questline - next quests")
        self.setMinimumSize(240, 150)
        self._drag = None
        self._quitting = False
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
        self.quick = QLineEdit()
        self.quick.setPlaceholderText("Quick add to Inbox... (Enter)")
        self.quick.returnPressed.connect(self.quick_add)
        body.addWidget(self.quick)

        self.list_host = QWidget()
        self.list_layout = QVBoxLayout(self.list_host)
        self.list_layout.setContentsMargins(0, 0, 0, 0)
        self.list_layout.setSpacing(3)
        self.list_layout.addStretch(1)
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setFrameShape(QFrame.Shape.NoFrame)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        area.setWidget(self.list_host)
        body.addWidget(area, 1)
        v.addLayout(body, 1)

        foot = QHBoxLayout()
        foot.setContentsMargins(12, 0, 2, 2)
        self.more = QLabel("")
        self.more.setObjectName("muted")
        self.more.setStyleSheet("font-size:11px;")
        self.toast = QLabel("")
        self.toast.setStyleSheet("font-size:11px; color:%s;" % MUTED)
        foot.addWidget(self.more)
        foot.addWidget(self.toast, 1)
        foot.addWidget(QSizeGrip(self), 0, Qt.AlignmentFlag.AlignBottom | Qt.AlignmentFlag.AlignRight)
        v.addLayout(foot)

        for seq, fn in (("Ctrl+Z", self.main.undo), ("Ctrl+Y", self.main.redo),
                        ("Ctrl+Shift+Z", self.main.redo), ("Ctrl+M", self.main.toggle_mini),
                        ("Ctrl+N", self.quick.setFocus)):
            QShortcut(QKeySequence(seq), self).activated.connect(fn)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(lambda pos: self.options_menu(self.mapToGlobal(pos)))

    # ---- content
    def refresh(self):
        if not self.isVisible():
            return
        for r in self.rows:
            r.hide()
            r.deleteLater()
        self.rows = []
        ids = self.store.next_quests()
        limit = self.settings.get("mini_rows")
        late = sum(1 for qid in ids if self.store.due_state(qid) == "overdue")
        self.count.setText("%d to do" % len(ids) + (
            "  <span style='color:%s'>· %d overdue</span>" % (RED, late) if late else ""))
        if not ids:
            empty = QLabel("All clear - nothing is available right now.")
            empty.setObjectName("muted")
            empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.rows.append(empty)
            self.list_layout.insertWidget(0, empty)
        for i, qid in enumerate(ids[:limit]):
            row = MiniRow(self, qid)
            self.rows.append(row)
            self.list_layout.insertWidget(i, row)
        rest = len(ids) - limit
        self.more.setText("+ %d more" % rest if rest > 0 else "")

    def complete(self, qid):
        q = self.store.quests.get(qid)
        if q is None or q["done"]:
            self.refresh()
            return
        self.main.set_done(qid, True)
        self.show_toast('Done: "%s"  (Ctrl+Z to undo)' % q["title"])

    def quick_add(self):
        t = self.quick.text().strip()
        if not t:
            return
        self.store.add_to_inbox(t)
        self.quick.clear()
        self.main.schedule_refresh()
        self.show_toast("Added to Inbox")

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
        elif key == "mini_rows":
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
