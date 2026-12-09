"""The calendar view (Phase 19): the same quests as the map, laid out by date.

It takes the map's place in the main window (📅 button or Ctrl+K). The days and chips are
painted by one widget (DayGrid), so even a busy month is cheap. Nothing is worked out while
the calendar is hidden. The window does the actions (select, open, menu, move): see
window_calendar.py. The date working-out lives in calview.py (no Qt)."""
from PySide6.QtCore import Qt, QRectF, QMimeData, QPoint, QEvent, QSize
from PySide6.QtGui import QPainter, QColor, QPen, QDrag, QPixmap, QFontMetrics, QFont
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QCheckBox,
                               QListWidget, QListWidgetItem, QToolTip, QApplication, QFrame,
                               QAbstractItemView, QStyledItemDelegate, QStyle)

from . import calview
from .store import DAY_ABBR, closed
from .theme import (BG, PANEL, CARD, BORDER, TEXT, MUTED, AMBER, TEAL, BLUE, DUE_STYLE,
                    IMPORTANCE_STYLE, blend)

MIME = "application/x-questline-quest"      # what a dragged chip carries: the quest id
HEAD_H = 24             # the weekday names row
NUM_H = 22              # the day number at the top of each square
GAP = 3
CHIP_H = {"month": 20, "week": 40}
DONE_FILL = "#17302b"
CHAPTER_ROLE = Qt.ItemDataRole.UserRole + 1     # No-deadline row: its chapter ("" = not shown)


def drag_quest(source, qid, pixmap=None):
    """Start dragging a quest (a chip, or a row of the No-deadline list)."""
    mime = QMimeData()
    mime.setData(MIME, qid.encode("utf-8"))
    drag = QDrag(source)
    drag.setMimeData(mime)
    if pixmap is not None:
        drag.setPixmap(pixmap)
        drag.setHotSpot(QPoint(12, pixmap.height() // 2))
    drag.exec(Qt.DropAction.MoveAction)


def dropped_quest(ev):
    md = ev.mimeData()
    if md is None or not md.hasFormat(MIME):
        return None
    return bytes(md.data(MIME)).decode("utf-8")


class DayGrid(QWidget):
    """The squares (one per day) with their quest chips."""

    def __init__(self, cal):
        super().__init__()
        self.cal = cal
        self.setMouseTracking(True)
        self.setAcceptDrops(True)
        self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self.setMinimumSize(420, 300)
        self.cells, self.chips, self.mores = [], [], []     # (QRectF, date / qid / date)
        self.drop_day = None            # the square under a quest being dragged
        self._press = None              # (qid, pos) of a pressed chip

    # ---- where things are
    def lay_out(self):
        cal = self.cal
        days = cal.days
        self.cells, self.chips, self.mores = [], [], []
        if not days:
            return
        rows = len(days) // 7
        w, h = self.width(), self.height()
        cw, ch = w / 7.0, (h - HEAD_H) / float(rows)
        chip_h = CHIP_H[cal.view]
        for i, d in enumerate(days):
            r = QRectF((i % 7) * cw, HEAD_H + (i // 7) * ch, cw, ch)
            self.cells.append((r, d))
            ids = cal.by_day.get(d, [])
            if not ids:
                continue
            room = int((ch - NUM_H - 4) // (chip_h + GAP))
            room = max(room, 1)
            shown = ids if len(ids) <= room else ids[:room - 1]
            y = r.top() + NUM_H
            for qid in shown:
                self.chips.append((QRectF(r.left() + 4, y, cw - 8, chip_h), qid))
                y += chip_h + GAP
            if len(shown) < len(ids):
                self.mores.append((QRectF(r.left() + 4, y, cw - 8, min(chip_h, 18)), d,
                                   len(ids) - len(shown)))

    def resizeEvent(self, ev):
        self.lay_out()
        super().resizeEvent(ev)

    def chip_at(self, pos):
        for r, qid in self.chips:
            if r.contains(pos):
                return qid
        return None

    def more_at(self, pos):
        for r, d, _n in self.mores:
            if r.contains(pos):
                return d
        return None

    def date_at(self, pos):
        for r, d in self.cells:
            if r.contains(pos):
                return d
        return None

    def chip_rect(self, qid):
        for r, q in self.chips:
            if q == qid:
                return r
        return None

    # ---- drawing
    def paintEvent(self, _ev):
        cal = self.cal
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(), QColor(BG))
        f = QFont(self.font())
        f.setPointSizeF(max(7.5, f.pointSizeF() - 1.5))
        p.setFont(f)
        cw = self.width() / 7.0
        for i in range(7):
            p.setPen(QColor(MUTED))
            p.drawText(QRectF(i * cw, 0, cw, HEAD_H), Qt.AlignmentFlag.AlignCenter, DAY_ABBR[i])
        today = cal.today()
        for r, d in self.cells:
            other_month = cal.view == "month" and d.month != cal.anchor.month
            fill = PANEL if d.weekday() < 5 else blend(PANEL, BG, 0.5)
            if other_month:
                fill = BG
            if d == today:
                fill = blend(PANEL, AMBER, 0.10)
            if d == self.drop_day:
                fill = blend(PANEL, BLUE, 0.30)
            p.fillRect(r.adjusted(0.5, 0.5, -0.5, -0.5), QColor(fill))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(QColor(BORDER), 1))
            p.drawRect(r)
            num = str(d.day) if d.day != 1 else "%d %s" % (d.day, calview.MONTH_ABBR[d.month - 1])
            nr = QRectF(r.left() + 6, r.top() + 3, r.width() - 12, NUM_H - 6)
            if d == today:
                p.setPen(QPen(QColor(AMBER), 2))
                p.drawRect(r.adjusted(1, 1, -1, -1))
                fm = QFontMetrics(p.font())
                tw = fm.horizontalAdvance(num) + 10
                pill = QRectF(nr.left() - 3, nr.top(), tw, nr.height())
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(AMBER))
                p.drawRoundedRect(pill, 7, 7)
                p.setPen(QColor("#1a1405"))
                p.drawText(pill, Qt.AlignmentFlag.AlignCenter, num)
            else:
                p.setPen(QColor("#5a6676" if other_month else MUTED))
                p.drawText(nr, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, num)
        for r, qid in self.chips:
            self.paint_chip(p, r, qid)
        for r, _d, n in self.mores:
            p.setPen(QColor(BLUE))
            p.drawText(r.adjusted(4, 0, 0, 0), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                       "+%d more" % n)
        p.end()

    def paint_chip(self, p, r, qid):
        cal = self.cal
        info = cal.info.get(qid)
        if info is None:
            return
        p.save()
        p.setOpacity(1.0 if info["match"] else 0.22)
        if info["done"]:
            fill, edge, txt = DONE_FILL, blend(TEAL, PANEL, 0.4), blend(TEAL, MUTED, 0.5)
        else:
            fill, edge, txt = DUE_STYLE.get(info["state"], DUE_STYLE["later"])
            txt = TEXT
        sel = qid == cal.selected()
        p.setPen(QPen(QColor(BLUE if sel else edge), 2 if sel else 1))
        p.setBrush(QColor(fill))
        p.drawRoundedRect(r.adjusted(0.5, 0.5, -0.5, -0.5), 5, 5)
        x = r.left() + 6
        if info["cat"]:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(info["cat"]))
            p.drawRoundedRect(QRectF(r.left() + 1.5, r.top() + 3, 3, r.height() - 6), 1.5, 1.5)
        fm = QFontMetrics(p.font())
        mark, mcol = IMPORTANCE_STYLE.get(info["importance"], ("", MUTED))
        if info["done"]:
            mark, mcol = "✓", TEAL
        line = QRectF(x, r.top(), r.right() - x - 4, r.height())
        if cal.view == "week":
            top = QRectF(x, r.top() + 2, line.width(), r.height() / 2 - 2)
            bottom = QRectF(x, r.top() + r.height() / 2, line.width(), r.height() / 2 - 2)
            small = []
            if info["time"]:
                small.append(info["time"])
            if cal.all_chapters:
                small.append(info["chapter"])
            if mark:
                p.setPen(QColor(mcol))
                p.drawText(top, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, mark)
                top.setLeft(top.left() + fm.horizontalAdvance(mark) + 5)
            p.setPen(QColor(MUTED))
            p.drawText(top, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                       fm.elidedText("  ·  ".join(small), Qt.TextElideMode.ElideRight, int(top.width())))
            p.setPen(QColor(txt))
            p.drawText(bottom, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                       fm.elidedText(info["title"], Qt.TextElideMode.ElideRight, int(bottom.width())))
        else:
            if mark:
                p.setPen(QColor(mcol))
                p.drawText(line, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, mark)
                line.setLeft(line.left() + fm.horizontalAdvance(mark) + 4)
            text = info["title"]
            if info["time"]:
                text = info["time"] + " " + text
            p.setPen(QColor(txt))
            p.drawText(line, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                       fm.elidedText(text, Qt.TextElideMode.ElideRight, int(line.width())))
        p.restore()

    def chip_pixmap(self, qid):
        r = self.chip_rect(qid)
        if r is None:
            return None
        pm = QPixmap(int(r.width()), int(r.height()))
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setFont(self.font())
        self.paint_chip(p, QRectF(0, 0, r.width(), r.height()), qid)
        p.end()
        return pm

    # ---- mouse
    def mousePressEvent(self, ev):
        pos = ev.position()
        if ev.button() == Qt.MouseButton.LeftButton:
            qid = self.chip_at(pos)
            self._press = (qid, pos) if qid else None
            if qid is None and self.more_at(pos) is None:
                self.cal.owner.cal_select(None)
        elif ev.button() == Qt.MouseButton.RightButton:
            qid = self.chip_at(pos)
            if qid is not None:
                self.cal.owner.cal_menu(qid, ev.globalPosition().toPoint())

    def mouseMoveEvent(self, ev):
        if self._press is None or not (ev.buttons() & Qt.MouseButton.LeftButton):
            return
        qid, start = self._press
        if (ev.position() - start).manhattanLength() < QApplication.startDragDistance():
            return
        self._press = None
        if calview.can_move(self.cal.store, qid):
            drag_quest(self, qid, self.chip_pixmap(qid))
        else:
            self.cal.owner.statusBar().showMessage(
                "Done quests stay on the day they were finished.", 3000)

    def mouseReleaseEvent(self, ev):
        if ev.button() != Qt.MouseButton.LeftButton:
            return
        pos = ev.position()
        if self._press is not None:
            self.cal.owner.cal_select(self._press[0])
        else:
            d = self.more_at(pos)
            if d is not None:
                self.cal.show_week_of(d)
        self._press = None

    def mouseDoubleClickEvent(self, ev):
        qid = self.chip_at(ev.position())
        if qid is not None and ev.button() == Qt.MouseButton.LeftButton:
            self._press = None
            self.cal.owner.cal_open(qid)

    def event(self, ev):
        if ev.type() == QEvent.Type.ToolTip:
            pos = ev.position() if hasattr(ev, "position") else ev.pos()
            qid = self.chip_at(QPoint(int(pos.x()), int(pos.y())))
            if qid is not None:
                QToolTip.showText(ev.globalPos(), self.cal.tooltip(qid), self)
            else:
                QToolTip.hideText()
            return True
        return super().event(ev)

    # ---- dropping a quest on a day
    def dragEnterEvent(self, ev):
        if dropped_quest(ev):
            ev.acceptProposedAction()

    def dragMoveEvent(self, ev):
        if not dropped_quest(ev):
            return
        d = self.date_at(ev.position())
        if d != self.drop_day:
            self.drop_day = d
            self.update()
        ev.acceptProposedAction()

    def dragLeaveEvent(self, ev):
        self.drop_day = None
        self.update()

    def dropEvent(self, ev):
        qid = dropped_quest(ev)
        d = self.date_at(ev.position())
        self.drop_day = None
        self.update()
        if qid and d is not None:
            ev.acceptProposedAction()
            self.cal.owner.cal_move(qid, d)


class UndatedRow(QStyledItemDelegate):
    """One row of the No-deadline list: the quest's title (up to 2 lines), its chapter on a
    smaller grey line under it (All chapters only), and a thin line between rows."""
    PAD = 6

    def fonts(self, option):
        small = QFont(option.font)
        small.setPointSizeF(max(7.0, small.pointSizeF() - 1.5))
        return option.font, small

    def text_width(self, option):
        return max(40, option.rect.width() - 2 * self.PAD)

    def sizeHint(self, option, index):
        big, small = self.fonts(option)
        w = max(40, self.parent().viewport().width() - 2 * self.PAD)
        fm = QFontMetrics(big)
        title_h = min(fm.boundingRect(0, 0, w, 1000, Qt.TextFlag.TextWordWrap,
                                      index.data()).height(), 2 * fm.lineSpacing())
        h = title_h + 2 * self.PAD
        if index.data(CHAPTER_ROLE):
            h += QFontMetrics(small).height() + 1
        return QSize(w + 2 * self.PAD, h)

    def paint(self, p, option, index):
        p.save()
        r = option.rect
        if option.state & QStyle.StateFlag.State_Selected:
            p.fillRect(r, QColor(CARD))
            p.fillRect(QRectF(r.left(), r.top(), 3, r.height()), QColor(BLUE))
        elif option.state & QStyle.StateFlag.State_MouseOver:
            p.fillRect(r, QColor(blend(BG, CARD, 0.5)))
        big, small = self.fonts(option)
        faded = index.data(Qt.ItemDataRole.ForegroundRole) is not None
        x, w = r.left() + self.PAD, self.text_width(option)
        chapter = index.data(CHAPTER_ROLE)
        ch_h = QFontMetrics(small).height() + 1 if chapter else 0
        title_box = QRectF(x, r.top() + self.PAD, w, r.height() - 2 * self.PAD - ch_h)
        p.setFont(big)
        p.setPen(QColor("#4a5462" if faded else TEXT))
        p.drawText(title_box, Qt.TextFlag.TextWordWrap | Qt.AlignmentFlag.AlignLeft
                   | Qt.AlignmentFlag.AlignTop, index.data())
        if chapter:
            p.setFont(small)
            p.setPen(QColor("#4a5462" if faded else MUTED))
            fm = QFontMetrics(small)
            p.drawText(QRectF(x, title_box.bottom() + 1, w, ch_h),
                       Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                       fm.elidedText(chapter, Qt.TextElideMode.ElideRight, int(w)))
        p.setPen(QPen(QColor(BORDER), 1))           # the divider under each row
        p.drawLine(r.left() + 2, r.bottom(), r.right() - 2, r.bottom())
        p.restore()


class UndatedList(QListWidget):
    """The "No deadline" list beside the calendar. Drag a quest from here onto a day; drag a
    chip here to remove its deadline."""

    def __init__(self, cal):
        super().__init__()
        self.cal = cal
        self.setAcceptDrops(True)
        self.setDragEnabled(True)
        self.setDragDropMode(QAbstractItemView.DragDropMode.DragDrop)
        self.setWordWrap(True)
        self.setItemDelegate(UndatedRow(self))
        self.setResizeMode(QListWidget.ResizeMode.Adjust)     # rows re-measured on resize
        self.setMouseTracking(True)
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(self.on_menu)
        self.itemClicked.connect(lambda it: cal.owner.cal_select(it.data(Qt.ItemDataRole.UserRole)))
        self.itemDoubleClicked.connect(lambda it: cal.owner.cal_open(it.data(Qt.ItemDataRole.UserRole)))

    def on_menu(self, pos):
        it = self.itemAt(pos)
        if it is not None:
            self.cal.owner.cal_menu(it.data(Qt.ItemDataRole.UserRole), self.viewport().mapToGlobal(pos))

    def startDrag(self, _actions):
        it = self.currentItem()
        if it is not None:
            drag_quest(self, it.data(Qt.ItemDataRole.UserRole))

    def dragEnterEvent(self, ev):
        if dropped_quest(ev):
            ev.acceptProposedAction()

    def dragMoveEvent(self, ev):
        if dropped_quest(ev):
            ev.acceptProposedAction()

    def dropEvent(self, ev):
        qid = dropped_quest(ev)
        if qid and self.cal.store.quests.get(qid, {}).get("due"):
            ev.acceptProposedAction()
            self.cal.owner.cal_move(qid, None)


class CalendarView(QWidget):
    """The calendar page: a bar (◀ Today ▶, the month, Month / Week, All chapters), the days,
    and the No-deadline list."""

    def __init__(self, owner):
        super().__init__()
        self.setObjectName("calendar")
        self.owner = owner
        self.store = owner.store
        st = owner.settings
        self.view = st.get("calendar_view")
        self.all_chapters = st.get("calendar_all")
        self.anchor = self.today()
        self.days, self.by_day, self.info = [], {}, {}
        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 8, 10, 10)
        lay.setSpacing(8)
        bar = QHBoxLayout()
        bar.setSpacing(6)
        self.btn_prev = QPushButton("◀")
        self.btn_prev.setToolTip("Earlier  (Page Up)")
        self.btn_prev.clicked.connect(lambda: self.step(-1))
        self.btn_today = QPushButton("Today")
        self.btn_today.setToolTip("Back to today  (Home)")
        self.btn_today.clicked.connect(self.go_today)
        self.btn_next = QPushButton("▶")
        self.btn_next.setToolTip("Later  (Page Down)")
        self.btn_next.clicked.connect(lambda: self.step(1))
        for b in (self.btn_prev, self.btn_next):
            b.setObjectName("calNav")
        self.title = QLabel("")
        self.title.setObjectName("calTitle")
        self.all_tick = QCheckBox("All chapters")
        self.all_tick.setToolTip("Show the quests of every chapter, not just this one")
        self.all_tick.setChecked(self.all_chapters)
        self.all_tick.toggled.connect(self.set_all)
        self.btn_month = QPushButton("Month")
        self.btn_week = QPushButton("Week")
        for b, v in ((self.btn_month, "month"), (self.btn_week, "week")):
            b.setObjectName("miniTab")
            b.setCheckable(True)
            b.setMinimumWidth(72)           # bold when picked: never cut off
            b.clicked.connect(lambda _c=False, v=v: self.set_view(v))
        self.btn_map = QPushButton("Back to map")
        self.btn_map.setToolTip("Back to the quest map  (Esc or Ctrl+K)")
        self.btn_map.clicked.connect(lambda: owner.show_calendar(False))
        for w in (self.btn_prev, self.btn_today, self.btn_next):
            bar.addWidget(w)
        bar.addSpacing(8)
        bar.addWidget(self.title, 1)
        bar.addWidget(self.all_tick)
        bar.addSpacing(8)
        bar.addWidget(self.btn_month)
        bar.addWidget(self.btn_week)
        bar.addSpacing(8)
        bar.addWidget(self.btn_map)
        lay.addLayout(bar)
        body = QHBoxLayout()
        body.setSpacing(10)
        self.grid = DayGrid(self)
        body.addWidget(self.grid, 1)
        side = QFrame()
        side.setObjectName("calSide")
        side.setFixedWidth(190)
        sl = QVBoxLayout(side)
        sl.setContentsMargins(0, 0, 0, 0)
        sl.setSpacing(4)
        self.undated_head = QLabel("NO DEADLINE")
        self.undated_head.setObjectName("h")
        self.undated = UndatedList(self)
        self.undated.setToolTip("Drag a quest onto a day to give it a deadline. "
                                "Drag a chip here to remove its deadline")
        sl.addWidget(self.undated_head)
        sl.addWidget(self.undated, 1)
        self.side = side
        body.addWidget(side)
        lay.addLayout(body, 1)

    # ---- the clock and selection come from the window (tests set a fake clock there)
    def now(self):
        return self.owner.now_fn()

    def today(self):
        return self.now().date()

    def selected(self):
        return self.owner.selected

    def chapters(self):
        return None if self.all_chapters else [self.owner.cur]

    # ---- moving around
    def step(self, n):
        self.anchor = calview.shift(self.view, self.anchor, n)
        self.refresh()

    def go_today(self):
        self.anchor = self.today()
        self.refresh()

    def show_week_of(self, d):
        self.anchor = d
        self.set_view("week")

    def set_view(self, view):
        self.view = view
        self.owner.settings.set("calendar_view", view)
        self.owner.settings.save()
        self.refresh()

    def set_all(self, on):
        self.all_chapters = bool(on)
        self.owner.settings.set("calendar_all", self.all_chapters)
        self.owner.settings.save()
        self.refresh()

    # ---- filling in
    def refresh(self):
        """Work out what is shown. Called only while the calendar is on screen."""
        st, now = self.store, self.now()
        self.btn_month.setChecked(self.view == "month")
        self.btn_week.setChecked(self.view == "week")
        self.title.setText(calview.title(self.view, self.anchor))
        self.days = calview.shown_days(self.view, self.anchor)
        cids = self.chapters()
        self.by_day = calview.by_day(st, self.days, cids, now)
        undated = calview.undated(st, cids)
        f = self.owner.filter_cat
        names = {c["id"]: c["name"] for c in st.chapters}
        self.info = {}
        for ids in list(self.by_day.values()) + [undated]:
            for qid in ids:
                q = st.quests[qid]
                self.info[qid] = {
                    "title": q["title"], "done": bool(q["done"]), "importance": q["importance"],
                    "state": st.due_state(qid, now), "time": q["due_time"] if not q["done"] else "",
                    "chapter": names.get(q["chapter"], ""),
                    "cat": st.cat_color(q.get("category")) if q.get("category") else None,
                    "match": calview.matches(st, qid, f, now)}
        self.fill_undated(undated)
        self.grid.lay_out()
        self.grid.update()

    def fill_undated(self, ids):
        lst = self.undated
        lst.blockSignals(True)
        lst.clear()
        sel = self.selected()
        for qid in ids:
            info = self.info[qid]
            mark = IMPORTANCE_STYLE.get(info["importance"], ("", MUTED))[0]
            text = (mark + " " if mark and mark != "low" else "") + info["title"]
            it = QListWidgetItem(text)
            it.setData(Qt.ItemDataRole.UserRole, qid)
            it.setData(CHAPTER_ROLE, info["chapter"] if self.all_chapters else "")
            it.setToolTip(self.tooltip(qid))
            if not info["match"]:
                it.setForeground(QColor("#4a5462"))
            lst.addItem(it)
            if qid == sel:
                lst.setCurrentItem(it)
        if sel not in ids:
            lst.clearSelection()
        self.undated_head.setText("NO DEADLINE  (%d)" % len(ids) if ids else "NO DEADLINE")
        lst.blockSignals(False)

    def tooltip(self, qid):
        st = self.store
        q = st.quests.get(qid)
        if q is None:
            return ""
        lines = [q["title"], self.info.get(qid, {}).get("chapter", "")]
        if q["done"]:
            d = calview.done_day(q)
            lines.append("Done " + calview.day_name(d) if d else "Done")
        else:
            lines.append(st.due_long(qid, self.now()))
            if not closed(q):
                lines.append("Drag to another day to move the deadline")
        lines.append("Double-click: show it on the map")
        return "\n".join(x for x in lines if x)

    def update_selection(self):
        """The selected quest changed: only the outline moves, nothing is worked out again."""
        sel = self.selected()
        self.undated.blockSignals(True)
        for i in range(self.undated.count()):
            it = self.undated.item(i)
            if it.data(Qt.ItemDataRole.UserRole) == sel:
                self.undated.setCurrentItem(it)
                break
        else:
            self.undated.clearSelection()
        self.undated.blockSignals(False)
        self.grid.update()
