"""The calendar view in the main window (Phase 19): switching between the map and the
calendar, and what clicking, double-clicking, right-clicking and dragging a chip does.

Part of MainWindow (see window.py). The calendar itself is calview_ui.py."""

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import QMenu, QPushButton, QStackedWidget

from . import calview
from .calview_ui import CalendarView


class CalendarMixin:
    def build_calendar_button(self):
        """The 📅 button in the top bar."""
        self.btn_cal = QPushButton("📅")
        self.btn_cal.setObjectName("focusBtn")
        self.btn_cal.setCheckable(True)
        self.btn_cal.setToolTip("Calendar: the quests by date instead of the map  (Ctrl+K)")
        self.btn_cal.clicked.connect(lambda: self.show_calendar(not self.calendar_shown()))
        return self.btn_cal

    def build_calendar(self):
        """A stack holding the map and the calendar (the map shows first)."""
        self.cal = CalendarView(self)
        self.centre = QStackedWidget()
        self.centre.addWidget(self.view)
        self.centre.addWidget(self.cal)
        for seq, fn in (("Escape", lambda: self.show_calendar(False)),
                        ("Space", self.toggle_selected_done),
                        ("D", self.pick_deadline_selected),
                        ("Delete", self.delete_selected),
                        ("PgUp", lambda: self.cal.step(-1)),
                        ("PgDown", lambda: self.cal.step(1)),
                        ("Home", self.cal.go_today)):
            sc = QShortcut(QKeySequence(seq), self.cal)     # the whole calendar, also the
            sc.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)   # No-deadline list
            sc.activated.connect(fn)
        return self.centre

    def calendar_shown(self):
        return self.centre.currentWidget() is self.cal

    def show_calendar(self, on=True):
        self.flush_panel_edits()
        self.btn_cal.setChecked(bool(on))
        if on == self.calendar_shown():
            return
        if on:
            self.cal.refresh()
            self.centre.setCurrentWidget(self.cal)
            self.cal.grid.setFocus()
        else:
            self.centre.setCurrentWidget(self.view)
            self.view.setFocus()
            self.wake_anim()                    # the map's animation paused meanwhile

    def refresh_calendar(self):
        """Fill the calendar again, but only while it is on screen (otherwise it costs nothing)."""
        cal = getattr(self, "cal", None)
        if cal is not None and self.calendar_shown():
            cal.refresh()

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
