"""The main Questline window: top bar, chapter list, quest map and detail panel."""
import json
import os
import datetime

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QAction, QKeySequence, QShortcut
from PySide6.QtWidgets import (QMainWindow, QWidget, QFrame, QVBoxLayout, QHBoxLayout, QLabel,
                               QPushButton, QComboBox, QProgressBar, QStackedWidget, QMessageBox,
                               QGraphicsScene, QSystemTrayIcon, QApplication, QFileDialog,
                               QBoxLayout, QSplitter, QSizePolicy)

from .config import VERSION, INBOX, DESC_SAVE_DELAY_MS, SETTINGS_FILE
from .store import Store, History, valid_url
from .settings import Settings
from .mini import MiniWindow
from .map_items import QuestView
from .icons import bell_icon, app_icon
from .editors import ChapterList
from .reminders_ui import ReminderWindow
from .help import show_help
from . import endday
from . import motion
from .parts_ui import name_main_window
from .window_day import DayMixin
from .window_layout import LayoutMixin, PANEL_W
from .window_panel import PanelMixin
from .window_chapters import ChapterMixin
from .window_menus import MenuMixin
from .window_map import MapMixin
from .window_calendar import CalendarMixin
from .window_eggs import EggsMixin
from .window_team import TeamMixin
from .window_team_mail import TeamMailMixin
from .window_admin import AdminMixin


class MainWindow(LayoutMixin, DayMixin, PanelMixin, ChapterMixin, MenuMixin, MapMixin, CalendarMixin,
                 EggsMixin, TeamMixin, TeamMailMixin, AdminMixin, QMainWindow):
    def __init__(self, data_file):
        super().__init__()
        self.setWindowTitle("Questline %s" % VERSION)
        self.setWindowIcon(app_icon())
        self._quitting = False          # True while "Quit" really closes (not just to the tray)
        self._closed = False            # really closed: late timers must do nothing
        self.resize(1280, 780)
        self.store = Store(data_file)
        self.settings = Settings(os.path.join(os.path.dirname(os.path.abspath(data_file)), SETTINGS_FILE))
        self.calm = self.settings.get("calm_mode")     # every animation off (v0.24: not just cards)
        motion.set_calm(self.calm)
        motion.install()                # buttons and pop-up windows animate (v0.24)
        self.setStatusBar(motion.SlideBar())    # new messages slide in
        self._bar_vals = {}             # progress bar values last shown: they glide from there
        self.mini = None
        self.cur = next((c["id"] for c in self.store.user_chapters_in_order() if not c.get("special")), INBOX)
        self.selected = None            # the one selected quest (None when 0 or several)
        self.sel_set = []               # every selected quest on the map
        self.clip, self.clip_text = [], None    # copied quests, and the text put on the clipboard
        self.guides = []                # Alt-snap guide lines while dragging
        self._scene_cid = self._hint = None   # chapter on the map now; its "Right-click here" hint
        self._snap_axes = (False, False)
        self.panel_qid = None           # quest whose fields are currently shown in the panel
        self._task_row = None           # task to keep selected after the next panel refresh
        self.nodes, self.edges = {}, []
        self.link_drag = None           # state of a link being dragged between dots
        self._loading = False
        self._save_failed = False
        self.filter_cat = ""
        self.focus_dlg = None           # the morning window while it is open
        self.end_dlg = None             # the finish window ("How was your day?") while it is open
        self.export_dlg = None          # the Excel export window while it is open
        self.now_fn = datetime.datetime.now     # tests put a fake clock here
        self.search_win = None          # the Search window (Ctrl+F), made the first time
        self.progress_win = None        # the Progress page (Ctrl+P, v0.25), made the first time
        self._rename_from_map = False   # F2 / Enter on the map: Enter in the title goes back
        self.pick_folder_fn = lambda start: QFileDialog.getExistingDirectory(
            self, "Where should backups go?", start)        # tests replace it
        self.log_file = endday.log_path(data_file)
        self.new_day(self.now_fn().date(), refresh=False)  # a new day: empty focus list
        self.history = History(self.store.snapshot())
        self.desc_timer = QTimer(self)  # notes are saved after a short pause in typing
        self.desc_timer.setSingleShot(True)
        self.desc_timer.setInterval(DESC_SAVE_DELAY_MS)
        self.desc_timer.timeout.connect(self.commit_desc)
        self.save_retry = QTimer(self)  # runs only while saving is failing
        self.save_retry.setInterval(3000)
        self.save_retry.timeout.connect(self.save)
        self.build_ui()
        self.setup_eggs()               # easter eggs (v0.22): only listen, never slow anything
        self.mini = MiniWindow(self)    # always-on-top "next quests" window (hidden until asked)
        self.rem_win = ReminderWindow(self)
        self.tray = self.make_tray()    # None where Windows has no tray (or in tests)
        self.save()                     # writes the file in the current format right away
        self.refresh_all()
        self.center_view()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(16)
        self.clock = QTimer(self)       # deadlines change state as time passes
        self.clock.timeout.connect(self.refresh_due_states)
        self.clock.start(60 * 1000)
        self.remind_timer = QTimer(self)    # reminders are checked every 20 s
        self.remind_timer.timeout.connect(self.check_reminders)
        self.remind_timer.start(20 * 1000)
        QTimer.singleShot(1500, self.check_reminders)   # missed while closed: shown at start-up
        self.day_timer = QTimer(self)       # midnight reset, the 08:30 and 16:00 windows
        self.day_timer.timeout.connect(self.check_day)
        self.day_timer.start(30 * 1000)
        QTimer.singleShot(1200, self.check_day)         # started before 10:00: ask right away
        self.setup_team()                   # team folder (v0.23): all of it in the background

    # ---- saving / undo / redo
    def save(self):
        try:
            self.store.save()
        except OSError as e:
            first = not self._save_failed
            self._save_failed = True
            self.save_retry.start()     # keep trying in the background
            self.statusBar().showMessage("NOT SAVED - retrying every few seconds...", 0)
            if first:                   # warn once per failure streak; not modal (v0.23.9):
                box = QMessageBox(QMessageBox.Icon.Warning, "Could not save",   # timers save too
                                  "Your changes could not be written to\n%s\n\n%s\n\n"
                                  "Another program is probably holding the file open. Questline will "
                                  "keep retrying in the background; your changes are kept in memory. "
                                  "Do not close Questline until the bottom bar says 'Saved'."
                                  % (self.store.path, e), QMessageBox.StandardButton.Ok, self)
                box.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
                box.setModal(False)
                box.show()
            return False
        if self._save_failed:
            self.statusBar().showMessage("Saved.", 4000)
        self._save_failed = False
        self.save_retry.stop()
        return True

    def commit(self, key=None):
        """Call after every change to the data: records an undo step and saves.
        Changes with the same key made close together (typing a note) become one step."""
        if not self.history.commit(self.store.snapshot(), key):
            return False
        self.save()
        self.egg_changed()
        return True

    def commit_desc(self):
        if self.panel_qid:
            self.commit(key="desc:" + self.panel_qid)

    def flush_panel_edits(self):
        """Apply anything typed in the panel that has not been committed yet.
        Returns True if the map needs redrawing (title changed)."""
        if self.desc_timer.isActive():
            self.desc_timer.stop()
            self.commit_desc()
        q = self.store.quests.get(self.panel_qid)
        if q is None or self._loading:
            return False
        redraw = False
        t = self.title_edit.text().strip()
        if t and t != q["title"]:
            q["title"] = t
            redraw = True
        w = self.wait_edit.text().strip()
        if q["waiting"] and w != q["waiting_on"]:
            q["waiting_on"] = w
            redraw = True
        u = self.jira_edit.text().strip()       # only if typed here: a link set from the menu,
        if (self._jira_typed and u != q["jira_url"]          # mini window or undo must survive
                and (not u or valid_url(u))):
            self.store.set_jira_url(q["id"], u)
            redraw = True
        if redraw:
            self.commit()
        return redraw

    def undo(self):
        self.flush_panel_edits()
        snap = self.history.undo()
        if snap is not None:
            self.restore(snap)
            self.egg_undone()

    def redo(self):
        self.flush_panel_edits()
        snap = self.history.redo()
        if snap is not None:
            self.restore(snap)

    def restore(self, snap):
        before = self.store.quests
        self.store.load_state(json.loads(snap))
        if self.team_carry(before):         # the team already knows: keep it (v0.23.1)
            self.history.current = self.store.snapshot()
        self.save()
        if self.store.chapter(self.cur) is None:
            self.cur = INBOX
        if self.selected not in self.store.quests:
            self.selected = None
        else:
            self.cur = self.store.quests[self.selected]["chapter"]
        self.refresh_all()

    def closeEvent(self, ev):
        self.flush_panel_edits()
        if self.tray is not None and self.settings.get("close_to_tray") and not self._quitting:
            ev.ignore()                     # keep running in the tray so reminders still come
            self.hide()
            if not self.settings.get("tray_hint_shown"):
                self.tray.showMessage("Questline is still running",
                                      "It stays here so your reminders keep working.\n"
                                      "Right-click this icon > Quit to close it.",
                                      QSystemTrayIcon.MessageIcon.Information, 8000)
                self.settings.set("tray_hint_shown", True)
                self.settings.save()
            return
        if self._save_failed and not self.save():
            ans = QMessageBox.question(
                self, "Unsaved changes",
                "Your latest changes are still NOT saved (the file is locked).\n\n"
                "Close anyway and lose them?")
            if ans != QMessageBox.StandardButton.Yes:
                ev.ignore()
                return
        self.timer.stop()
        self.save_retry.stop()
        self.clock.stop()
        self.remind_timer.stop()
        self.day_timer.stop()
        if self.focus_dlg is not None:
            self.focus_dlg.close()
        if self.end_dlg is not None:
            self.end_dlg.close()
        if self.export_dlg is not None:
            self.export_dlg.close()
        self.egg_close_all()
        self.team_close_all()
        self.settings.set("mini_visible", self.mini.isVisible())
        self.settings.save()
        self.mini.close_for_quit()
        self.rem_win.close()
        if self.tray is not None:
            self.tray.hide()
        self._closed = True
        super().closeEvent(ev)
        if self._quitting and self.tray is not None:
            QTimer.singleShot(0, QApplication.instance().quit)

    def quit_app(self):
        """Tray > Quit: really close (closing the window only hides it to the tray)."""
        self._quitting = True
        self.close()
        if not self._closed:                # cancelled (unsaved changes), also when hidden
            self._quitting = False

    # ---- UI construction
    def build_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        top = QFrame()
        top.setObjectName("top")
        self.top = top
        tv = QVBoxLayout(top)
        tv.setContentsMargins(20, 0, 20, 0)
        tv.setSpacing(6)
        tl = QHBoxLayout()                  # row 1 (everything, side by side)
        tl.setSpacing(10)
        self.top_row2 = QHBoxLayout()       # row 2: the buttons, in the tall layout (Phase 17)
        self.top_row2.setSpacing(10)
        tv.addLayout(tl)
        tv.addLayout(self.top_row2)
        self.top_row1 = tl
        t = QLabel("Questline")
        t.setObjectName("appTitle")
        self.chapter_label = QLabel("")
        self.chapter_label.setObjectName("muted")
        self.chapter_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.chapter_label.setMinimumWidth(60)      # a long chapter name is cut, never widens
        self.overall_label = QLabel("")
        self.overall_label.setObjectName("muted")
        self.overall_bar = QProgressBar()
        self.overall_bar.setFixedWidth(120)
        self.overall_bar.setTextVisible(False)
        self.filter_combo = QComboBox()
        self.filter_combo.setMinimumWidth(190)
        self.filter_combo.setToolTip("Highlight matching quests (others fade out)")
        self.filter_combo.activated.connect(self.on_filter_changed)
        b_quick = QPushButton("Quick add  (Ctrl+N)")
        b_quick.clicked.connect(self.quick_add)
        b_new = QPushButton("+ New quest")
        b_new.clicked.connect(self.new_quest_here)
        self.btn_focus = QPushButton("🎯")
        self.btn_focus.setObjectName("focusBtn")
        self.btn_focus.setToolTip("Focus: pick today's focus quests and your arrival time.  "
                                  "Right-click for focus settings")
        self.btn_focus.clicked.connect(lambda: self.open_focus())
        self.btn_focus.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.btn_focus.customContextMenuRequested.connect(self.focus_menu)
        self.btn_end = QPushButton("🌙")
        self.btn_end.setObjectName("focusBtn")
        self.btn_end.setToolTip("End day: how was your day? Writes today's entry in the day log.  "
                                "Right-click for end of day settings")
        self.btn_end.clicked.connect(lambda: self.open_end())
        self.btn_end.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.btn_end.customContextMenuRequested.connect(self.end_menu)
        self.build_calendar_button()        # 📅 (Phase 19)
        b_mini = QPushButton("Mini")
        b_mini.setToolTip("Always-on-top list of your next quests  (Ctrl+M)")
        b_mini.clicked.connect(self.toggle_mini)
        self.btn_calm = QPushButton("Calm")
        self.btn_calm.setCheckable(True)
        self.btn_calm.setChecked(self.calm)
        self.btn_calm.setToolTip("Calm mode: turn off all animations (smoother on slow PCs)")
        self.btn_calm.toggled.connect(self.set_calm)
        self.btn_bell = QPushButton("")
        self.btn_bell.setObjectName("bell")
        self.btn_bell.setIcon(bell_icon())
        self.btn_bell.clicked.connect(self.show_reminders)
        b_help = QPushButton("?")
        b_help.setToolTip("Shortcuts & controls  (F1)")
        b_help.setFixedWidth(40)
        b_help.clicked.connect(lambda: show_help(self))
        tl.addWidget(t)
        tl.addWidget(self.chapter_label, 1)
        for w in (self.filter_combo, self.overall_label, self.overall_bar):
            tl.addWidget(w)
        self.top_buttons = [b_quick, b_new, self.btn_focus, self.btn_end, self.btn_cal, b_mini, self.btn_calm,
                            self.btn_bell, b_help]
        for w in self.top_buttons:
            tl.addWidget(w)
        root.addWidget(top)

        body = QBoxLayout(QBoxLayout.Direction.LeftToRight)     # TopToBottom in the tall layout
        body.setSpacing(0)
        self.body = body
        side = QFrame()
        side.setObjectName("side")
        side.setFixedWidth(230)
        self.side = side
        sl = QBoxLayout(QBoxLayout.Direction.TopToBottom, side)
        sl.setContentsMargins(12, 10, 12, 12)
        self.side_layout = sl
        hrow = QHBoxLayout()
        hrow.setContentsMargins(0, 0, 0, 0)
        h = QLabel("CHAPTERS")
        h.setObjectName("h")
        self.chapters_head = h
        self.btn_fold = QPushButton("«")
        self.btn_fold.setObjectName("foldBtn")
        self.btn_fold.setToolTip("Fold the chapter list away  (Ctrl+B)")
        self.btn_fold.clicked.connect(lambda: self.set_chapters_folded(True))
        hrow.addWidget(h)
        hrow.addStretch(1)
        hrow.addWidget(self.btn_fold)
        sl.addLayout(hrow)
        self.chap_list = ChapterList()
        self.chap_list.setToolTip("Drag to reorder.  Double-click (F2) to rename.  Right-click for more.")
        self.chap_list.currentItemChanged.connect(self.on_chapter_selected)
        self.chap_list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.chap_list.customContextMenuRequested.connect(self.chapter_menu)
        self.chap_list.moved.connect(self.on_chapter_moved)
        self.chap_list.rename_requested.connect(
            lambda row: self.rename_chapter(self.chap_list.item(row).data(Qt.ItemDataRole.UserRole)))
        sl.addWidget(self.chap_list, 1)
        self.b_chap = QPushButton("+ Chapter")
        self.b_chap.setToolTip("New empty chapter, or a ready-made questline from a template")
        self.b_chap.clicked.connect(self.chapter_add_menu)
        sl.addWidget(self.b_chap)
        body.addWidget(side)
        self.side_strip = QFrame()          # what is left while the chapter list is folded
        self.side_strip.setObjectName("side")
        self.side_strip.setFixedWidth(34)
        ss = QBoxLayout(QBoxLayout.Direction.TopToBottom, self.side_strip)
        ss.setContentsMargins(3, 10, 3, 10)
        self.strip_layout = ss
        self.btn_unfold = QPushButton("»")
        self.btn_unfold.setObjectName("foldBtn")
        self.btn_unfold.setToolTip("Show the chapter list  (Ctrl+B)")
        self.btn_unfold.clicked.connect(lambda: self.set_chapters_folded(False))
        ss.addWidget(self.btn_unfold)
        ss.addStretch(1)
        body.addWidget(self.side_strip)
        self.set_chapters_folded(self.settings.get("chapters_folded"), save=False)

        self.scene = QGraphicsScene(self)
        self.scene.selectionChanged.connect(self.on_selection)
        self.view = QuestView(self.scene, self.show_context)
        map_keys = [(Qt.Key.Key_Delete, self.delete_selected),            # only while the map
                    (Qt.Key.Key_Space, self.toggle_selected_done),        # has focus, so typing
                    (Qt.Key.Key_Escape, self.cancel_link),                # in fields is safe
                    (Qt.Key.Key_D, self.pick_deadline_selected),
                    (Qt.Key.Key_J, self.jira_key),
                    (Qt.Key.Key_R, lambda: self.pick_reminder()),
                    (Qt.Key.Key_L, lambda: self.pick_links()),
                    ("Ctrl+C", self.copy_selected), ("Ctrl+X", self.cut_selected),
                    ("Ctrl+V", self.paste), ("Ctrl+D", self.duplicate_selected),
                    ("Ctrl+A", self.select_all),
                    (Qt.Key.Key_Return, self.add_next_key), (Qt.Key.Key_Enter, self.add_next_key),
                    (Qt.Key.Key_F2, self.rename_selected)]
        for i, key in enumerate((Qt.Key.Key_1, Qt.Key.Key_2, Qt.Key.Key_3, Qt.Key.Key_4)):
            map_keys.append((key, lambda i=i: self.importance_key(i)))
        for key, fn in map_keys:
            sc = QShortcut(QKeySequence(key), self.view)
            sc.setContext(Qt.ShortcutContext.WidgetShortcut)
            sc.activated.connect(fn)
        self.split = QSplitter(Qt.Orientation.Horizontal)        # map | panel (or map / panel)
        self.split.setChildrenCollapsible(False)
        self.split.addWidget(self.build_calendar())      # the map, or the calendar (Phase 19)
        body.addWidget(self.split, 1)

        panel = QFrame()
        panel.setObjectName("panel")
        panel.setFixedWidth(PANEL_W)
        self.panel = panel
        pl = QVBoxLayout(panel)
        pl.setContentsMargins(0, 0, 0, 0)
        self.stack = QStackedWidget()
        empty = QLabel("Select a quest on the map\nto see its details.")
        empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        empty.setObjectName("muted")
        self.stack.addWidget(empty)
        self.stack.addWidget(self.build_detail())
        self.stack.addWidget(self.build_multi())
        pl.addWidget(self.stack)
        self.split.addWidget(panel)
        self.split.setStretchFactor(0, 1)
        self.split.setStretchFactor(1, 0)
        self.split.splitterMoved.connect(self.on_split_moved)
        root.addLayout(body, 1)
        self.apply_layout(self.wanted_layout(), force=True)

        act = QAction("Quick add", self)
        act.setShortcut(QKeySequence("Ctrl+N"))
        act.triggered.connect(self.quick_add)
        self.addAction(act)
        for seq, fn in (("Ctrl+Z", self.undo), ("Ctrl+Y", self.redo), ("Ctrl+Shift+Z", self.redo),
                        ("F1", lambda: show_help(self)), ("Ctrl+M", self.toggle_mini),
                        ("Ctrl+E", lambda: self.open_export()),
                        ("Ctrl+F", self.open_search), ("Ctrl+0", self.zoom_to_fit),
                        ("Ctrl+P", lambda: self.open_progress()),
                        ("Ctrl+K", lambda: self.show_calendar(not self.calendar_shown())),
                        ("Ctrl+L", lambda: self.show_page("map" if self.page() == "time" else "time")),
                        ("Ctrl+T", lambda: self.open_team()),
                        ("Ctrl+Shift+S", lambda: self.export_backup()),
                        ("Ctrl+B", lambda: self.set_chapters_folded(not self.side.isHidden()))):
            sc2 = QShortcut(QKeySequence(seq), self)
            sc2.activated.connect(fn)
        name_main_window(self)              # part names (Phase 14): tooltips, help picture

    # ---- refreshing
    def schedule_refresh(self):
        self.commit()
        QTimer.singleShot(0, self.refresh_all)

    def refresh_all(self):
        self.refresh_sidebar()
        self.refresh_filter()
        self.refresh_scene()
        self.refresh_panel()
        done, total = self.store.overall_progress()
        val = int(100 * done / total) if total else 0
        motion.glide_bar(self.overall_bar, self._bar_vals.get("overall"), val)
        self._bar_vals["overall"] = val
        self.overall_label.setText("Overall %d%%" % (100 * done / total if total else 0))
        ch = self.store.chapter(self.cur)
        self.chapter_label.setText("Chapter: " + (ch["name"] if ch else ""))
        self.refresh_focus_button()
        self.refresh_calendar()
        if self.mini is not None:
            self.mini.refresh()
        if getattr(self, "rem_win", None) is not None:
            self.rem_win.prune()

    # ---- mini window
    def toggle_mini(self):
        self.flush_panel_edits()
        show = not self.mini.isVisible()
        if show:
            self.mini.place()               # back on screen if monitors changed
            self.mini.show()
            self.mini.raise_()
        else:
            self.mini.hide()
            if self.isMinimized() or not self.isVisible():
                self.bring_to_front()       # never leave the user with no window at all
        self.settings.set("mini_visible", show)
        self.settings.save()

    def bring_to_front(self):
        if self.isMinimized() or not self.isVisible():
            self.showNormal()
        self.raise_()
        self.activateWindow()

    def open_quest(self, qid):
        """Show a quest on the map (used by double-click in the mini window)."""
        q = self.store.quests.get(qid)
        if q is None:
            return
        self.flush_panel_edits()
        self.cur, self.selected = q["chapter"], qid
        self.refresh_all()
        self.bring_to_front()
        node = self.nodes.get(qid)
        if node is not None:
            self.view.centerOn(node)

    def overdue_ids(self):
        return frozenset(qid for qid in self.store.quests if self.store.due_state(qid) == "overdue")

    def tick(self):
        """~60 times a second while something moves: hover easing. The slow pulse of available
        cards only needs ~30 frames a second, so it is redrawn every other tick.
        When nothing is moving the timer stops, so an idle map costs no CPU at all;
        hovering a card or rebuilding the map starts it again (wake_anim)."""
        if not self.isVisible() or self.isMinimized() or self.page() != "map":
            self.timer.stop()               # nobody sees the map (v0.23.9): showEvent wakes it
            return
        self._frame = getattr(self, "_frame", 0) + 1
        slow = self._frame % 2 == 0
        busy = False
        for n in self.nodes.values():
            if n.animate():
                busy = True
            if n.pulses():
                busy = True
                if slow:
                    n.pulse += 0.07
                    n.update()
        if not busy:
            self.timer.stop()

    def wake_anim(self):
        """Something may need animating: make sure the frame timer runs."""
        t = getattr(self, "timer", None)
        if t is not None and not t.isActive():
            t.start(16)

    def set_calm(self, on):
        """Calm mode: no animations at all (cards, buttons, windows, bars, zoom). For slow PCs."""
        self.calm = bool(on)
        motion.set_calm(self.calm)
        self.settings.set("calm_mode", self.calm)
        self.settings.save()
        if self.btn_calm.isChecked() != self.calm:
            self.btn_calm.setChecked(self.calm)
        for n in self.nodes.values():
            n.update()
        self.wake_anim()
        self.statusBar().showMessage("Calm mode on: animations are off." if self.calm
                                     else "Calm mode off.", 3000)
