"""The calendar and the milestone timeline in the main window: switching between the map and
them (📅 menu), and what clicking, double-clicking, right-clicking and dragging a chip does.

Part of MainWindow (see window.py). The pages are calview_ui.py and
timeline_ui.py (v0.27)."""

from PySide6.QtCore import Qt, QPoint
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import QMenu, QPushButton, QStackedWidget

from . import calview
from .calview_ui import CalendarView
from .timeline_ui import TimelineView


class CalendarMixin:
    def build_calendar_button(self):
        """The 📅 button in the top bar."""
        self.btn_cal = QPushButton("📅")
        self.btn_cal.setObjectName("focusBtn")
        self.btn_cal.setCheckable(True)
        self.btn_cal.setToolTip("Calendar (Ctrl+K) or milestone timeline (Ctrl+L) instead of the map")
        self.btn_cal.clicked.connect(self.page_menu)
        return self.btn_cal

    def page_menu(self):
        """Click 📅: choose what the middle of the window shows."""
        self.btn_cal.setChecked(self.page() != "map")       # the click itself changes nothing
        m = QMenu(self)
        m.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        for text, page in (("Quest map\tEsc", "map"), ("Calendar\tCtrl+K", "cal"),
                           ("Milestone timeline\tCtrl+L", "time")):
            a = m.addAction(text, lambda page=page: self.show_page(page))
            a.setCheckable(True)
            a.setChecked(self.page() == page)
        m.popup(self.btn_cal.mapToGlobal(QPoint(0, self.btn_cal.height())))
        return m

    def build_calendar(self):
        """A stack holding the map, the calendar and the timeline (the map shows first)."""
        self.cal = CalendarView(self)
        self.time = TimelineView(self)
        self.centre = QStackedWidget()
        self.centre.addWidget(self.view)
        self.centre.addWidget(self.cal)
        self.centre.addWidget(self.time)
        for page, home in ((self.cal, self.cal.go_today), (self.time, self.time.fit)):
            for seq, fn in (("Escape", lambda: self.show_page("map")),
                            ("Space", self.toggle_selected_done),
                            ("D", self.pick_deadline_selected),
                            ("Delete", self.delete_selected),
                            ("PgUp", lambda page=page: page.step(-1)),
                            ("PgDown", lambda page=page: page.step(1)),
                            ("Home", home)):
                sc = QShortcut(QKeySequence(seq), page)         # the whole page, also the
                sc.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)   # No-deadline list
                sc.activated.connect(fn)
        return self.centre

    def calendar_shown(self):
        return self.centre.currentWidget() is self.cal

    def show_calendar(self, on=True):
        self.show_page("cal" if on else "map")

    def page(self):
        """What the middle shows: "map", "cal" or "time"."""
        w = self.centre.currentWidget()
        return "cal" if w is self.cal else "time" if w is self.time else "map"

    def show_page(self, page):
        self.flush_panel_edits()
        self.btn_cal.setChecked(page != "map")
        if page == self.page():
            return
        if page == "cal":
            self.cal.refresh()
            self.centre.setCurrentWidget(self.cal)
            self.cal.grid.setFocus()
        elif page == "time":
            self.time.refresh()
            self.centre.setCurrentWidget(self.time)
            self.time.chart.setFocus()
        else:
            self.centre.setCurrentWidget(self.view)
            self.view.setFocus()
            self.wake_anim()                    # the map's animation paused meanwhile

    def refresh_calendar(self):
        """Fill the calendar or timeline again, but only while it is on screen (otherwise it
        costs nothing)."""
        cal = getattr(self, "cal", None)
        if cal is not None and self.calendar_shown():
            cal.refresh()
        elif cal is not None and self.page() == "time":
            self.time.refresh()

    # ---- what the chips do
    def cal_select(self, qid):
        """Click a chip: select that quest (its details show in the panel). None = nothing."""
        if self.flush_panel_edits():
            self.refresh_all()
        q = self.store.quests.get(qid) if qid else None
        if q is not None and q["chapter"] != self.cur:       # "All chapters": follow the quest
            self.cur = q["chapter"]
            self.refresh_sidebar()
            ch = self.store.chapter(self.cur)
            self.chapter_label.setText("Chapter: " + (ch["name"] if ch else ""))
        self.selected = q["id"] if q is not None else None
        self.sel_set = [self.selected] if self.selected else []
        self.refresh_scene()                # the map keeps the same selection
        self.refresh_panel()
        self.cal.update_selection()
        self.time.update_selection()

    def cal_open(self, qid):
        """Double-click a chip: back to the map, on that quest."""
        self.show_calendar(False)
        self.open_quest(qid)

    def cal_menu(self, qid, gpos):
        """Right-click a chip: the same menu as a card on the map."""
        if qid not in self.store.quests:
            return
        if self.selected != qid:
            self.cal_select(qid)
        menu = QMenu(self)
        acts = {}

        def add(text, fn, parent=menu):
            a = parent.addAction(text)
            acts[a] = fn
            return a

        self.quest_menu(menu, add, qid)
        chosen = menu.exec(gpos)
        if chosen in acts:
            acts[chosen]()

    def cal_move(self, qid, day):
        """A chip dropped on a day (or on the No-deadline list: day None). Ctrl+Z undoes it."""
        self.flush_panel_edits()
        if not calview.move_due(self.store, qid, day):
            return False
        self.schedule_refresh()
        title = self.store.quests[qid]["title"]
        if day is None:
            msg = "Deadline removed: %s" % title
        else:
            msg = "Deadline moved to %s: %s" % (calview.day_name(day), title)
        self.statusBar().showMessage(msg + "   (Ctrl+Z undoes it)", 5000)
        return True
