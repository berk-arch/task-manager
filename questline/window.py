"""The main Questline window: top bar, chapter list, quest map and detail panel."""
import json

import os
import math
import datetime

from PySide6.QtCore import Qt, QTimer, QSize, QPoint, QUrl
from PySide6.QtGui import (QColor, QPen, QAction, QKeySequence, QShortcut, QDesktopServices,
                           QCursor, QGuiApplication)
from PySide6.QtWidgets import (
    QMainWindow, QWidget, QFrame, QVBoxLayout, QHBoxLayout, QLabel,
    QPushButton, QLineEdit, QPlainTextEdit, QListWidgetItem, QComboBox,
    QProgressBar, QStackedWidget, QMenu, QInputDialog, QMessageBox, QCheckBox,
    QGraphicsScene, QGraphicsSimpleTextItem, QGraphicsPathItem, QGraphicsLineItem,
    QSystemTrayIcon, QApplication)

from .config import (VERSION, GRID, INBOX, DESC_SAVE_DELAY_MS, PORT_MATCH, PORT_SNAP,
                     IMPORTANCE, DUE_WEEK_DAYS, SETTINGS_FILE, NODE_W, NODE_H)
from .store import Store, History, valid_url
from .settings import Settings
from .mini import MiniWindow
from .theme import (PANEL, MUTED, BLUE, AMBER, TEAL, RED, STATUS_STYLE, DUE_TEXT_COLOR,
                    IMPORTANCE_STYLE, swatch)
from .map_items import QuestNode, Edge, QuestView, PORT_DIR, port_curve
from .layout import snap_to_neighbours, align_row, align_column, space_evenly, text_to_titles
from .icons import TrashButton, bell_icon, app_icon, link_icon
from .editors import TitleEdit, TaskList, ChapterList
from . import links_ui
from .links_ui import WAITS, BLOCKS
from .reminders import pending, summary, remind_choices
from .reminders_ui import ReminderWindow, ReminderSettingsDialog
from .help import show_help
from .dialogs import ask_deadline, ask_reminder, quick_dates
from .templates import TEMPLATES
from .focus import morning_due
from .focus_ui import FocusDialog, FocusSettingsDialog
from . import endday
from .endday_ui import EndDayDialog, EndDaySettingsDialog
from .report_ui import ExportDialog, save_report
from . import parts
from .parts_ui import name_main_window


class MainWindow(QMainWindow):
    def __init__(self, data_file):
        super().__init__()
        self.setWindowTitle("Questline %s" % VERSION)
        self.setWindowIcon(app_icon())
        self._quitting = False          # True while "Quit" really closes (not just to the tray)
        self._closed = False            # really closed: late timers must do nothing
        self.resize(1280, 780)
        self.store = Store(data_file)
        self.settings = Settings(os.path.join(os.path.dirname(os.path.abspath(data_file)), SETTINGS_FILE))
        self.calm = self.settings.get("calm_mode")     # card animations off
        self.mini = None
        self.cur = next((c["id"] for c in self.store.user_chapters_in_order() if not c.get("special")), INBOX)
        self.selected = None            # the one selected quest (None when 0 or several)
        self.sel_set = []               # every selected quest on the map
        self.clip, self.clip_text = [], None    # copied quests, and the text put on the clipboard
        self.guides = []                # Alt-snap guide lines while dragging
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
        self.log_file = endday.log_path(data_file)
        self.new_day(datetime.date.today())     # a new day: empty focus list, carry the rest
        self.history = History(self.store.snapshot())
        self.desc_timer = QTimer(self)  # notes are saved after a short pause in typing
        self.desc_timer.setSingleShot(True)
        self.desc_timer.setInterval(DESC_SAVE_DELAY_MS)
        self.desc_timer.timeout.connect(self.commit_desc)
        self.save_retry = QTimer(self)  # runs only while saving is failing
        self.save_retry.setInterval(3000)
        self.save_retry.timeout.connect(self.save)
        self.build_ui()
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

    # ---- saving / undo / redo
    def save(self):
        try:
            self.store.save()
        except OSError as e:
            first = not self._save_failed
            self._save_failed = True
            self.save_retry.start()     # keep trying in the background
            self.statusBar().showMessage("NOT SAVED - retrying every few seconds...", 0)
            if first:                   # warn once per failure streak
                QMessageBox.warning(self, "Could not save",
                                    "Your changes could not be written to\n%s\n\n%s\n\n"
                                    "Another program is probably holding the file open. Questline will "
                                    "keep retrying in the background; your changes are kept in memory. "
                                    "Do not close Questline until the bottom bar says 'Saved'."
                                    % (self.store.path, e))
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

    def redo(self):
        self.flush_panel_edits()
        snap = self.history.redo()
        if snap is not None:
            self.restore(snap)

    def restore(self, snap):
        self.store.load_state(json.loads(snap))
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
        if self.isVisible():                # cancelled (unsaved changes)
            self._quitting = False

    # ---- tray icon and reminders
    def make_tray(self):
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return None
        tray = QSystemTrayIcon(app_icon(), self)
        tray.setToolTip("Questline")
        m = QMenu(self)
        m.addAction("Show Questline", self.bring_to_front)
        m.addAction("Mini window  (Ctrl+M)", self.toggle_mini)
        m.addAction("Reminders", self.show_reminders)
        m.addAction("Export to Excel...  (Ctrl+E)", lambda: self.open_export())
        m.addSeparator()
        m.addAction("Reminder settings...", self.reminder_settings)
        m.addSeparator()
        m.addAction("Quit Questline", self.quit_app)
        tray.setContextMenu(m)
        self._tray_menu = m
        tray.activated.connect(lambda reason: self.bring_to_front()
                               if reason == QSystemTrayIcon.ActivationReason.Trigger else None)
        tray.messageClicked.connect(self.show_reminders)
        tray.show()
        QApplication.instance().setQuitOnLastWindowClosed(False)   # the tray keeps it alive
        return tray

    def show_reminders(self):
        self.rem_win.show_quietly()
        self.rem_win.activateWindow()

    def update_bell(self):
        b = getattr(self, "btn_bell", None)
        if b is None:
            return
        n = self.rem_win.count() if getattr(self, "rem_win", None) is not None else 0
        b.setText(" %d" % n if n else "")
        b.setToolTip(parts.tip("bell_btn", "Reminders: %d waiting for you" % n if n
                               else "Reminders (none right now)"))
        b.setProperty("hot", bool(n))
        b.style().unpolish(b)
        b.style().polish(b)

    def check_reminders(self, now=None):
        """Every 20 s (and at start-up): show reminders that came due. Each is shown once."""
        now = now or datetime.datetime.now()
        cfg = self.settings.values
        show, quiet = pending(self.store, now, cfg)
        summ = summary(self.store, now, cfg)
        keys = [r.key for r in show] + quiet + ([summ[0]] if summ else [])
        if not keys:
            return []
        self.store.mark_reminded(keys, now)
        try:
            self.store.save()           # not an undo step: undo must never bring one back
        except OSError:
            pass                        # the normal save retry will write it later
        late = summ[1] if summ else []
        if not show and not late:
            return []
        self.rem_win.add(show, late)
        self.notify(show, late)
        return show

    def notify(self, show, late):
        st = self.store
        lines = ["%s - %s" % (st.quests[r.qid]["title"], r.text) for r in show[:3]]
        if len(show) > 3:
            lines.append("... and %d more" % (len(show) - 3))
        if late:
            lines.append("%d quest%s overdue" % (len(late), " is" if len(late) == 1 else "s are"))
        title = "Questline reminder" if len(show) + bool(late) == 1 else "Questline: %d reminders" % (
            len(show) + bool(late))
        if self.tray is not None:
            self.tray.showMessage(title, "\n".join(lines), QSystemTrayIcon.MessageIcon.Information, 10000)
        if self.settings.get("reminder_popup") or self.tray is None:
            self.rem_win.show_quietly()

    def reminder_settings(self):
        if ReminderSettingsDialog(self.rem_win if self.rem_win.isVisible() else self, self.settings,
                                  self.tray is not None).exec():
            self.statusBar().showMessage("Reminder settings saved.", 3000)
            self.check_reminders()

    def set_reminder(self, ids, when, quiet=False):
        """when: datetime / 'YYYY-MM-DDTHH:MM' / '' (remove). One undo step for all ids."""
        ids = [i for i in ids if i in self.store.quests]
        for qid in ids:
            self.store.set_reminder(qid, when)
        self.schedule_refresh()
        if not quiet and ids:
            if when:
                w = when if isinstance(when, str) else when.strftime("%Y-%m-%dT%H:%M")
                self.statusBar().showMessage("Reminder set for %s.  (Ctrl+Z to undo)"
                                             % w.replace("T", " "), 4000)
            else:
                self.statusBar().showMessage("Reminder removed.", 3000)

    def fill_remind_menu(self, menu, ids, add):
        now = datetime.datetime.now()
        for label, when in remind_choices(now, self.settings.values):
            add("%s   (%s)" % (label, when.strftime("%a %H:%M")),
                lambda when=when: self.set_reminder(ids, when), menu)
        menu.addSeparator()
        add("Pick date and time...  (R)", lambda: self.pick_reminder(ids), menu)
        if any(self.store.quests[i]["remind_at"] for i in ids if i in self.store.quests):
            add("Remove reminder", lambda: self.set_reminder(ids, ""), menu)

    def pick_reminder(self, ids=None):
        ids = ids if ids is not None else self.sel_ids()
        ids = [i for i in ids if i in self.store.quests]
        if not ids:
            self.statusBar().showMessage("Select a quest first.", 3000)
            return
        q = self.store.quests[ids[0]]
        title = q["title"] if len(ids) == 1 else "%d quests" % len(ids)
        r = ask_reminder(self, title, q["remind_at"] if len(ids) == 1 else "")
        if r is not None:
            self.set_reminder(ids, r)

    def remind_button_menu(self):
        q = self.current_quest()
        if q is None:
            return
        m = QMenu(self)
        acts = {}

        def add(text, fn, parent):
            a = parent.addAction(text)
            acts[a] = fn
            return a
        self.fill_remind_menu(m, [q["id"]], add)
        chosen = m.exec(self.remind_btn.mapToGlobal(self.remind_btn.rect().bottomLeft()))
        if chosen in acts:
            acts[chosen]()

    def complete_from_reminder(self, qid):
        q = self.store.quests.get(qid)
        if q is None:
            return True
        if self.store.status(qid) == "locked":
            self.statusBar().showMessage("Locked - finish the quests it requires first.", 4000)
            self.open_quest(qid)
            return False
        self.set_done(qid, True)
        self.statusBar().showMessage('Completed "%s".  (Ctrl+Z to undo)' % q["title"], 4000)
        return True

    def show_overdue(self):
        late = [qid for qid in self.store.quests if self.store.due_state(qid) == "overdue"]
        if late:
            self.open_quest(sorted(late, key=self.store.urgency_key)[0])
        self.filter_cat = "__overdue__"
        self.refresh_filter()
        self.apply_filter()
        self.bring_to_front()

    # ---- UI construction
    def build_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        top = QFrame()
        top.setObjectName("top")
        top.setFixedHeight(56)
        tl = QHBoxLayout(top)
        tl.setContentsMargins(20, 0, 20, 0)
        tl.setSpacing(10)
        t = QLabel("Questline")
        t.setObjectName("appTitle")
        self.chapter_label = QLabel("")
        self.chapter_label.setObjectName("muted")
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
        b_mini = QPushButton("Mini")
        b_mini.setToolTip("Always-on-top list of your next quests  (Ctrl+M)")
        b_mini.clicked.connect(self.toggle_mini)
        self.btn_calm = QPushButton("Calm")
        self.btn_calm.setCheckable(True)
        self.btn_calm.setChecked(self.calm)
        self.btn_calm.setToolTip("Calm mode: turn off card animations (smoother on slow PCs)")
        self.btn_calm.toggled.connect(self.set_calm)
        self.btn_bell = QPushButton("")
        self.btn_bell.setObjectName("bell")
        self.btn_bell.setIcon(bell_icon())
        self.btn_bell.clicked.connect(self.show_reminders)
        b_help = QPushButton("?")
        b_help.setToolTip("Shortcuts & controls  (F1)")
        b_help.setFixedWidth(40)
        b_help.clicked.connect(lambda: show_help(self))
        for w in (t, self.chapter_label):
            tl.addWidget(w)
        tl.addStretch(1)
        for w in (self.filter_combo, self.overall_label,
                  self.overall_bar, b_quick, b_new, self.btn_focus, self.btn_end, b_mini, self.btn_calm,
                  self.btn_bell, b_help):
            tl.addWidget(w)
        root.addWidget(top)

        body = QHBoxLayout()
        body.setSpacing(0)
        side = QFrame()
        side.setObjectName("side")
        side.setFixedWidth(230)
        self.side = side
        sl = QVBoxLayout(side)
        sl.setContentsMargins(12, 10, 12, 12)
        hrow = QHBoxLayout()
        hrow.setContentsMargins(0, 0, 0, 0)
        h = QLabel("CHAPTERS")
        h.setObjectName("h")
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
        ss = QVBoxLayout(self.side_strip)
        ss.setContentsMargins(3, 10, 3, 10)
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
                    ("Ctrl+A", self.select_all)]
        for i, key in enumerate((Qt.Key.Key_1, Qt.Key.Key_2, Qt.Key.Key_3, Qt.Key.Key_4)):
            map_keys.append((key, lambda i=i: self.importance_key(i)))
        for key, fn in map_keys:
            sc = QShortcut(QKeySequence(key), self.view)
            sc.setContext(Qt.ShortcutContext.WidgetShortcut)
            sc.activated.connect(fn)
        body.addWidget(self.view, 1)

        panel = QFrame()
        panel.setObjectName("panel")
        panel.setFixedWidth(290)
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
        body.addWidget(panel)
        root.addLayout(body, 1)

        act = QAction("Quick add", self)
        act.setShortcut(QKeySequence("Ctrl+N"))
        act.triggered.connect(self.quick_add)
        self.addAction(act)
        for seq, fn in (("Ctrl+Z", self.undo), ("Ctrl+Y", self.redo), ("Ctrl+Shift+Z", self.redo),
                        ("F1", lambda: show_help(self)), ("Ctrl+M", self.toggle_mini),
                        ("Ctrl+E", lambda: self.open_export()),
                        ("Ctrl+B", lambda: self.set_chapters_folded(not self.side.isHidden()))):
            sc2 = QShortcut(QKeySequence(seq), self)
            sc2.activated.connect(fn)
        name_main_window(self)              # part names (Phase 14): tooltips, help picture

    def build_detail(self):
        w = QWidget()
        w.setObjectName("detail")
        w.setStyleSheet("#detail{background:%s;}" % PANEL)
        v = QVBoxLayout(w)
        v.setContentsMargins(18, 18, 18, 18)
        v.setSpacing(10)
        self.tag = QLabel("")
        self.title_edit = TitleEdit()       # wraps onto up to 3 lines (Phase 10)
        self.title_edit.setStyleSheet("font-size:16px;font-weight:600;")
        self.title_edit.editingFinished.connect(self.on_title_edited)
        self.cat_combo = QComboBox()
        self.cat_combo.activated.connect(self.on_category_chosen)
        self.due_btn = QPushButton("No deadline")
        self.due_btn.setObjectName("dueBtn")
        self.due_btn.setToolTip("Set or change the deadline  (D)")
        self.due_btn.clicked.connect(lambda: self.pick_deadline(self.selected))
        self.imp_combo = QComboBox()
        self.imp_combo.setToolTip("Importance  (keys 1-4 on the map)")
        for i, name in enumerate(IMPORTANCE):
            self.imp_combo.addItem(name, i)
        self.imp_combo.activated.connect(self.on_importance_chosen)
        due_row = QHBoxLayout()
        due_row.setSpacing(8)
        due_row.addWidget(self.due_btn, 1)
        self.remind_btn = QPushButton("")
        self.remind_btn.setObjectName("remindBtn")
        self.remind_btn.setIcon(bell_icon(MUTED))
        self.remind_btn.clicked.connect(self.remind_button_menu)
        due_row.addWidget(self.imp_combo)
        self.wait_check = QCheckBox("Needs input from someone else")
        self.wait_check.clicked.connect(self.on_wait_clicked)
        self.wait_edit = QLineEdit()
        self.wait_edit.setPlaceholderText("Waiting on (name / team), optional")
        self.wait_edit.editingFinished.connect(self.on_wait_edited)
        self.jira_check = QCheckBox("Jira task   (shows “| J” after the title)")
        self.jira_check.setToolTip("Mark this quest as a Jira task  (J on the map)")
        self.jira_check.clicked.connect(self.on_jira_clicked)
        self.jira_edit = QLineEdit()
        self.jira_edit.setPlaceholderText("Jira link: https://...")
        self.jira_edit.setToolTip("Web address of the Jira task. Ctrl+click “| J” on the card to open it")
        self.jira_edit.editingFinished.connect(self.on_jira_edited)
        self.jira_edit.textEdited.connect(self.on_jira_typed)
        self._jira_typed = False
        self.jira_open = QPushButton("Open")
        self.jira_open.setToolTip("Open the Jira link in your web browser")
        self.jira_open.clicked.connect(lambda: self.open_jira(self.selected))
        jira_row = QHBoxLayout()
        jira_row.setSpacing(8)
        jira_row.addWidget(self.jira_edit, 1)
        jira_row.addWidget(self.jira_open)
        self.desc_edit = QPlainTextEdit()
        self.desc_edit.setPlaceholderText("Notes / description")
        self.desc_edit.setFixedHeight(72)
        self.desc_edit.textChanged.connect(self.on_desc_changed)
        self.req_label = QLabel("")         # side quests: "Optional. Hangs under: ..."
        self.req_label.setObjectName("muted")
        self.req_label.setWordWrap(True)
        self.links_box = QWidget()          # main quests: what it waits for / what waits for it
        self.links_box.setObjectName("linksBox")
        lv = QVBoxLayout(self.links_box)
        lv.setContentsMargins(0, 0, 0, 0)
        lv.setSpacing(2)
        head = QHBoxLayout()
        head.setSpacing(4)
        self.links_head = QLabel("WAITS FOR")
        self.links_head.setObjectName("h")
        self.links_add = QPushButton("+ Waits for...")
        self.links_add.setObjectName("linkBtn")
        self.links_add.setToolTip("Make this quest wait for other quests, in any chapter  (L on the map)")
        self.links_add.clicked.connect(lambda: self.pick_links())
        head.addWidget(self.links_head)
        head.addStretch(1)
        head.addWidget(self.links_add)
        lv.addLayout(head)
        self.links_rows = QVBoxLayout()
        self.links_rows.setSpacing(1)
        lv.addLayout(self.links_rows)
        self.sub_list = TaskList()          # each task in its own box (Phase 10)
        self.sub_list.toggled.connect(self.on_task_toggled)
        self.sub_list.renamed.connect(self.on_task_renamed)
        self.sub_list.moved.connect(self.on_task_moved)
        self.sub_list.deleted.connect(self.on_task_deleted)
        self.sub_list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.sub_list.customContextMenuRequested.connect(self.subtask_menu)
        self.sub_add = QLineEdit()
        self.sub_add.setPlaceholderText("Add a task and press Enter")
        self.sub_add.returnPressed.connect(self.add_subtask)
        self.btn_complete = QPushButton("Complete quest")
        self.btn_complete.setObjectName("primary")
        self.btn_complete.clicked.connect(self.toggle_complete)
        self.btn_del = TrashButton("Delete quest  (Del)")
        self.btn_del.clicked.connect(self.delete_selected)
        end_row = QHBoxLayout()
        end_row.setSpacing(8)
        end_row.addWidget(self.btn_complete, 1)        # wide, on the left
        end_row.addWidget(self.btn_del)
        for wdg in (self.tag, self.title_edit):
            v.addWidget(wdg)
        v.addLayout(due_row)
        for wdg in (self.remind_btn, self.cat_combo, self.wait_check, self.wait_edit, self.jira_check):
            v.addWidget(wdg)
        self.jira_box = QWidget()           # link box + Open: only shown for Jira tasks
        self.jira_box.setObjectName("jiraBox")
        jira_row.setContentsMargins(0, 0, 0, 0)
        self.jira_box.setLayout(jira_row)
        v.addWidget(self.jira_box)
        for wdg in (self.desc_edit, self.req_label, self.links_box):
            v.addWidget(wdg)
        hh = QLabel("TASKS")
        hh.setObjectName("h")
        v.addWidget(hh)
        v.addWidget(self.sub_list, 1)
        v.addWidget(self.sub_add)
        v.addLayout(end_row)
        return w

    def build_multi(self):
        """Panel shown while several quests are selected: edits apply to all of them."""
        w = QWidget()
        w.setObjectName("multi")
        w.setStyleSheet("#multi{background:%s;}" % PANEL)
        v = QVBoxLayout(w)
        v.setContentsMargins(18, 18, 18, 18)
        v.setSpacing(10)
        self.m_head = QLabel("")
        self.m_head.setStyleSheet("color:%s;font-weight:700;font-size:11px;" % BLUE)
        self.m_names = QLabel("")
        self.m_names.setObjectName("muted")
        self.m_names.setWordWrap(True)
        self.m_cat = QComboBox()
        self.m_cat.activated.connect(self.on_multi_category)
        self.m_due = QPushButton("Deadline...")
        self.m_due.setObjectName("dueBtn")
        self.m_due.setToolTip("Set the same deadline for all of them  (D)")
        self.m_due.clicked.connect(self.pick_deadline_selected)
        self.m_imp = QComboBox()
        self.m_imp.setToolTip("Importance for all of them  (keys 1-4 on the map)")
        self.m_imp.activated.connect(self.on_multi_importance)
        due_row = QHBoxLayout()
        due_row.setSpacing(8)
        due_row.addWidget(self.m_due, 1)
        due_row.addWidget(self.m_imp)
        self.m_wait = QCheckBox("Need input from someone else")
        self.m_wait.clicked.connect(lambda _c: self.toggle_flag_selected("waiting"))
        self.m_jira = QCheckBox("Jira tasks")
        self.m_jira.clicked.connect(lambda _c: self.toggle_flag_selected("jira"))
        self.m_links = QPushButton("  All wait for...")
        self.m_links.setIcon(link_icon())
        self.m_links.setToolTip("Make all selected quests wait for other quests, in any chapter  (L)")
        self.m_links.clicked.connect(lambda: self.pick_links())
        hint = QLabel("Right-click one of the selected quests for more: links, arrange, "
                      "move to a chapter, copy.\nCtrl+click adds or removes a quest.")
        hint.setObjectName("muted")
        hint.setWordWrap(True)
        self.m_complete = QPushButton("Complete all")
        self.m_complete.setObjectName("primary")
        self.m_complete.clicked.connect(self.toggle_selected_done)
        self.m_del = TrashButton("Delete these quests  (Del)")
        self.m_del.clicked.connect(self.delete_selected)
        end_row = QHBoxLayout()
        end_row.setSpacing(8)
        end_row.addWidget(self.m_complete, 1)
        end_row.addWidget(self.m_del)
        for wdg in (self.m_head, self.m_names, self.m_cat):
            v.addWidget(wdg)
        v.addLayout(due_row)
        for wdg in (self.m_wait, self.m_jira, self.m_links, hint):
            v.addWidget(wdg)
        v.addStretch(1)
        v.addLayout(end_row)
        return w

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
        self.overall_bar.setValue(int(100 * done / total) if total else 0)
        self.overall_label.setText("Overall %d%%" % (100 * done / total if total else 0))
        ch = self.store.chapter(self.cur)
        self.chapter_label.setText("Chapter: " + (ch["name"] if ch else ""))
        self.refresh_focus_button()
        if self.mini is not None:
            self.mini.refresh()
        if getattr(self, "rem_win", None) is not None:
            self.rem_win.prune()

    # ---- daily focus (Phase 11)
    def refresh_focus_button(self):
        done, total = self.store.focus_progress()
        self.btn_focus.setText("🎯 %d/%d" % (done, total) if total else "🎯")

    def new_day(self, today):
        """Start a new day if the saved one is older: the old day's log entry is written one
        last time (or as "no answer"), then the focus list starts empty. True if it changed."""
        if self.store.focus["date"] and self.store.focus["date"] < today.isoformat():
            if self.end_dlg is not None:            # still open from yesterday: put it away
                self.end_dlg.close()
            try:
                endday.finish_day(self.store, self.settings.values, self.log_file, today)
            except OSError:
                pass                                # the log is a nice-to-have: never block the day
        return self.store.roll_day(today)

    def check_day(self, now=None):
        """Every 30 s and at start-up: start a new day after midnight, open the morning
        window at 08:30 (or right after start, until 10:00) once a day, and the finish window
        at 16:00 (or later that evening, or at the overtime times)."""
        if self._closed:
            return False
        now = now or self.now_fn()
        if self.new_day(now.date()):
            self.flush_panel_edits()
            self.history = History(self.store.snapshot())   # undo never brings back yesterday
            self.save()
            self.refresh_all()
        if self.focus_dlg is None and morning_due(now, self.settings.values, self.store.daily):
            self.open_focus(now)
            return True
        if self.end_dlg is None and endday.end_due(now, self.settings.values, self.store.daily):
            self.open_end(now)
            return True
        return False

    def open_focus(self, now=None):
        """The morning window: greeting, arrival time and today's focus picker."""
        if self.focus_dlg is not None:
            self.focus_dlg.show()
            self.focus_dlg.raise_()
            self.focus_dlg.activateWindow()
            return self.focus_dlg
        self.flush_panel_edits()
        now = now or datetime.datetime.now()
        self.new_day(now.date())
        dlg = FocusDialog(self.store, self.settings, now)
        dlg.finished.connect(lambda result, d=dlg: self.focus_answered(d, bool(result)))
        self.focus_dlg = dlg
        self.save()                         # the day's greeting is remembered
        dlg.show()
        dlg.raise_()
        dlg.activateWindow()
        return dlg

    def focus_answered(self, dlg, done):
        if dlg is not self.focus_dlg:
            return
        self.focus_dlg = None
        self.store.daily["morning_asked"] = dlg.now.date().isoformat()
        if done:
            self.store.set_focus(dlg.picked_ids(), dlg.arrival())
            n = len(dlg.picked_ids())
            self.statusBar().showMessage("Today's focus: %d quest%s." % (n, "" if n == 1 else "s"), 4000)
        else:
            self.store.set_arrived(dlg.arrival())
        self.commit()
        self.save()                         # "asked today" is saved even when nothing else changed
        self.refresh_all()
        dlg.deleteLater()

    def focus_menu(self, pos):
        m = QMenu(self)
        m.addAction("Pick today's focus...", lambda: self.open_focus())
        m.addAction("Focus settings...", self.focus_settings)
        m.exec(self.btn_focus.mapToGlobal(pos))

    def focus_settings(self):
        if FocusSettingsDialog(self.settings, self).exec():
            self.statusBar().showMessage("Focus settings saved.", 3000)

    # ---- end of day (Phase 12)
    def open_end(self, now=None):
        """The finish window: "How was your day?", a note and overtime. Also the 🌙 End day
        button: after Save it doesn't pop up again that day (unless overtime was picked)."""
        if self.end_dlg is not None:
            self.end_dlg.show()
            self.end_dlg.raise_()
            self.end_dlg.activateWindow()
            return self.end_dlg
        self.flush_panel_edits()
        now = now or self.now_fn()
        self.new_day(now.date())
        dlg = EndDayDialog(self.store, self.settings, now)
        self.save()                         # the day's farewell line is remembered
        dlg.finished.connect(lambda _r, d=dlg: self.end_answered(d))
        self.end_dlg = dlg
        dlg.show()
        dlg.raise_()
        dlg.activateWindow()
        return dlg

    def end_answered(self, dlg):
        if dlg is not self.end_dlg:
            return
        self.end_dlg = None
        now, d, cfg = self.now_fn(), self.store.daily, self.settings.values
        if dlg.action == "later":
            endday.snooze(d, cfg, dlg.day, now)
        else:
            endday.answer(d, cfg, dlg.day, now, dlg.mood(), dlg.note.text(), dlg.overtime,
                          dlg.feel())
            msg = "Day saved in the log book."
            if d["end_next"]:
                msg = "Saved. Questline asks again at %s." % d["end_next"]
            try:
                endday.write_entry(self.log_file, dlg.day, endday.entry_for(self.store, dlg.day))
            except OSError as e:
                msg = "Could not write the day log (%s)." % e
            if self.settings.get("end_report") != dlg.report_box.isChecked():
                self.settings.set("end_report", dlg.report_box.isChecked())
                self.settings.save()
            if dlg.report_box.isChecked():
                msg += "  " + self.end_report(now)
            self.statusBar().showMessage(msg, 8000)
        self.save()                         # what was asked today is kept over a restart
        dlg.deleteLater()

    def end_report(self, now):
        """The finish window's "Also save the Excel report": same folder and chapters as the
        last export. The first time (no folder yet) the export window opens instead."""
        if not self.settings.get("report_folder"):
            self.open_export(now, note="Choose the folder for your daily report once; "
                                       "it's remembered for the next days.")
            return "Choose the report's folder in the export window."
        _, msg = save_report(self.store, self.settings, now)
        return msg

    # ---- Excel report (Phase 13)
    def open_export(self, now=None, note=""):
        if self.export_dlg is not None:
            self.export_dlg.show()
            self.export_dlg.raise_()
            self.export_dlg.activateWindow()
            return self.export_dlg
        self.flush_panel_edits()
        dlg = ExportDialog(self.store, self.settings, now or self.now_fn(), note=note)
        dlg.exported.connect(lambda path: self.statusBar().showMessage(
            "Excel report saved: %s" % path, 8000))
        dlg.finished.connect(lambda _r, d=dlg: self.export_closed(d))
        self.export_dlg = dlg
        dlg.show()
        dlg.raise_()
        dlg.activateWindow()
        return dlg

    def export_closed(self, dlg):
        if dlg is self.export_dlg:
            self.export_dlg = None
            dlg.deleteLater()

    def end_menu(self, pos):
        m = QMenu(self)
        m.addAction("How was your day?...", lambda: self.open_end())
        m.addAction("Open the day log", self.open_log)
        m.addAction("Export to Excel...  (Ctrl+E)", lambda: self.open_export())
        m.addAction("End of day settings...", self.end_settings)
        m.exec(self.btn_end.mapToGlobal(pos))

    def open_log(self):
        if not os.path.exists(self.log_file):
            self.statusBar().showMessage("No day log yet: it starts with your first answer.", 5000)
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(self.log_file))

    def end_settings(self):
        if EndDaySettingsDialog(self.settings, self).exec():
            self.statusBar().showMessage("End of day settings saved.", 3000)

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

    def refresh_sidebar(self):
        self._late_seen = self.overdue_ids()   # what the overdue counts below are based on
        self.chap_list.blockSignals(True)
        self.chap_list.clear()
        row = 0
        for i, c in enumerate(self.store.user_chapters_in_order()):
            done, total = self.store.progress(c["id"])
            item = QListWidgetItem()
            item.setData(Qt.ItemDataRole.UserRole, c["id"])
            item.setSizeHint(QSize(190, 60))
            self.chap_list.addItem(item)
            w = QWidget()
            w.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            lay = QVBoxLayout(w)
            lay.setContentsMargins(10, 8, 10, 8)
            lay.setSpacing(4)
            name = QLabel(c["name"])
            name.setStyleSheet("font-weight:600;background:transparent;")
            bar = QProgressBar()
            bar.setTextVisible(False)
            bar.setValue(int(100 * done / total) if total else 0)
            if c["id"] == INBOX:
                text = "%d waiting" % (total - done)
            else:
                text = "%d of %d done" % (done, total)
            late = sum(1 for q in self.store.chapter_quests(c["id"])
                       if self.store.due_state(q["id"]) == "overdue")
            if late:
                text += "  <span style='color:%s'>· %d overdue</span>" % (RED, late)
            info = QLabel(text)
            info.setObjectName("muted")
            for x in (name, bar, info):
                lay.addWidget(x)
            self.chap_list.setItemWidget(item, w)
            if c["id"] == self.cur:
                row = i
        self.chap_list.fixed = {i for i, c in enumerate(self.store.user_chapters_in_order())
                                if c.get("special")}         # Inbox and Loose stay put
        self.chap_list.setCurrentRow(row)
        self.chap_list.blockSignals(False)

    def refresh_filter(self):
        cb = self.filter_combo
        cb.clear()
        cb.addItem("All quests", "")
        cb.addItem("Overdue", "__overdue__")
        cb.addItem("Due this week", "__week__")
        cb.addItem("High & critical", "__high__")
        cb.addItem("Waiting on others", "__waiting__")
        cb.addItem("Jira tasks", "__jira__")
        cb.insertSeparator(cb.count())
        for c in self.store.categories:
            cb.addItem(swatch(c["color"]), c["name"], c["name"])
        idx = cb.findData(self.filter_cat)
        if idx < 0:
            self.filter_cat, idx = "", 0
        cb.setCurrentIndex(idx)

    def on_filter_changed(self, index):
        self.filter_cat = self.filter_combo.itemData(index) or ""
        self.apply_filter()

    def apply_filter(self):
        f = self.filter_cat
        for n in self.nodes.values():
            if not f:
                match = True
            elif f == "__waiting__":
                match = n.waiting
            elif f == "__jira__":
                match = n.jira
            elif f == "__overdue__":
                match = n.due_state == "overdue"
            elif f == "__week__":
                match = n.due_state != "none" and n.days_left is not None and n.days_left <= DUE_WEEK_DAYS
            elif f == "__high__":
                match = n.importance >= 2 and n.status != "done"
            else:
                match = n.cat_name == f
            n.setOpacity(1.0 if match else 0.22)

    def refresh_scene(self):
        self.cancel_link()
        self.scene.blockSignals(True)
        self.scene.clear()
        self.guides = []
        self.nodes, self.edges = {}, []
        qs = self.store.chapter_quests(self.cur)
        for q in qs:
            n = QuestNode(q["id"], self.store, self)
            self.scene.addItem(n)
            self.nodes[q["id"]] = n
        for q in qs:
            for d in q["deps"]:
                if d not in self.nodes:
                    continue
                kind = "side" if q["kind"] == "side" else "main"
                if kind == "main" and self.store.quests[d]["kind"] == "side":
                    continue
                e = Edge(self.nodes[d], self.nodes[q["id"]], kind)
                self.scene.addItem(e)
                self.edges.append(e)
        if not qs:
            hint = QGraphicsSimpleTextItem("Right-click here to add a quest")
            hint.setBrush(QColor(MUTED))
            hint.setPos(-110, -10)
            self.scene.addItem(hint)
        want = [self.selected] if self.selected else self.sel_set
        self.sel_set = [qid for qid in want if qid in self.nodes]
        for qid in self.sel_set:
            self.nodes[qid].setSelected(True)
        self.apply_filter()
        self.scene.blockSignals(False)
        self.wake_anim()                    # new cards may pulse

    def refresh_panel(self):
        q = self.store.quests.get(self.selected)
        if q is None:
            self.selected = self.panel_qid = None
            if len(self.sel_ids()) > 1:
                self.refresh_multi()
            else:
                self.stack.setCurrentIndex(0)
            return
        self._loading = True
        same_quest = self.panel_qid == q["id"]
        self.panel_qid = q["id"]
        self.stack.setCurrentIndex(1)
        st = self.store.status(q["id"])
        col = STATUS_STYLE[st][1]
        label = STATUS_STYLE[st][2].upper() + ("  ·  SIDE QUEST" if q["kind"] == "side" else "")
        if q["waiting"] and not q["done"]:
            label += "  ·  WAITING"
            col = BLUE
        self.tag.setText(label)
        self.tag.setStyleSheet("color:%s;font-weight:700;font-size:11px;" % col)
        self.title_edit.setText(q["title"])
        if self.desc_edit.toPlainText() != q["desc"]:   # keeps the cursor while typing
            self.desc_edit.setPlainText(q["desc"])
        self.refresh_due_button(q)
        self.refresh_remind_button(q)
        self.imp_combo.setCurrentIndex(q["importance"])
        self.imp_combo.setStyleSheet("color:%s;" % IMPORTANCE_STYLE[q["importance"]][1]
                                     if q["importance"] != 1 else "")

        self.cat_combo.clear()
        self.cat_combo.addItem("No category", "")
        for c in self.store.categories:
            self.cat_combo.addItem(swatch(c["color"]), c["name"], c["name"])
        self.cat_combo.addItem("+ New category...", "__new__")
        idx = self.cat_combo.findData(q["category"])
        self.cat_combo.setCurrentIndex(idx if idx >= 0 else 0)
        self.wait_check.setChecked(q["waiting"])
        self.wait_edit.setText(q["waiting_on"])
        self.wait_edit.setVisible(q["waiting"])        # only while ticked
        self.jira_check.setChecked(q["jira"])
        self.jira_edit.setText(q["jira_url"])
        self._jira_typed = False
        self.jira_box.setVisible(q["jira"])
        self.jira_open.setEnabled(bool(q["jira_url"]))
        self.check_jira_text(q["jira_url"])

        side = q["kind"] == "side"
        self.req_label.setVisible(side)
        self.links_box.setVisible(not side)
        if side:
            p = self.store.quests.get(q["deps"][0]) if q["deps"] else None
            self.req_label.setText("Optional. Hangs under: " + (p["title"] if p else "-"))
        else:
            self.refresh_links(q)
        keep = self._task_row if self._task_row is not None else (
            self.sub_list.currentRow() if same_quest else -1)
        self._task_row = None
        self.sub_list.set_tasks(q["subtasks"], keep)
        self.btn_complete.setText("Reopen quest" if q["done"] else "Complete quest")
        self.btn_complete.setEnabled(q["done"] or st != "locked")
        self._loading = False

    def refresh_remind_button(self, q):
        live = self.store.reminder_waiting(q["id"])
        b = self.remind_btn
        b.setIcon(bell_icon(AMBER if live else MUTED))
        b.setProperty("live", bool(live))
        b.style().unpolish(b)
        b.style().polish(b)
        b.setText("  Reminder: " + self.store.short_stamp(q["remind_at"]) if live else "  Remind me...")
        b.setToolTip(parts.tip("reminder_btn", (
            "Reminder: %s  (click to change)" % self.store.long_stamp(q["remind_at"])) if live
            else "Remind me about this quest...  (R on the map)"))

    def refresh_due_button(self, q, btn=None):
        btn = btn or self.due_btn
        state = self.store.due_state(q["id"])
        text = self.store.due_long(q["id"])
        if self.store.at_risk(q["id"]):
            text += "  - still locked!"
        btn.setText(text)
        btn.setStyleSheet("color:%s;" % (DUE_TEXT_COLOR[state] if q["due"] else MUTED))

    def refresh_due_states(self):
        """Every minute: let badges/filters/panel follow the clock (no full rebuild,
        so it never interrupts a drag)."""
        changed = False
        for n in self.nodes.values():
            changed = n.refresh_due() or changed
        if changed:
            self.apply_filter()
        # overdue counts in the chapter list cover every chapter, not just the visible one
        if changed or self.overdue_ids() != self._late_seen:
            self.refresh_sidebar()
        q = self.current_quest()
        if q is not None and not self._loading:
            self.refresh_due_button(q)
        self.mini.refresh()                 # badges/order follow the clock there too

    def tick(self):
        """~60 times a second while something moves: hover easing. The slow pulse of available
        cards only needs ~30 frames a second, so it is redrawn every other tick.
        When nothing is moving the timer stops, so an idle map costs no CPU at all;
        hovering a card or rebuilding the map starts it again (wake_anim)."""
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
        """Calm mode: no breathing outlines, hover switches at once. For slow PCs."""
        self.calm = bool(on)
        self.settings.set("calm_mode", self.calm)
        self.settings.save()
        if self.btn_calm.isChecked() != self.calm:
            self.btn_calm.setChecked(self.calm)
        for n in self.nodes.values():
            n.update()
        self.wake_anim()
        self.statusBar().showMessage("Calm mode on: card animations are off." if self.calm
                                     else "Calm mode off.", 3000)

    def center_view(self):
        if self.nodes:
            self.view.centerOn(self.scene.itemsBoundingRect().center())
        else:
            self.view.centerOn(0, 0)

    def zoom_to_fit(self, max_scale=1.0, min_scale=0.45):
        """Show the whole chapter, never zooming in past 100% or out past min_scale."""
        if not self.nodes:
            return
        rect = self.scene.itemsBoundingRect().adjusted(-40, -40, 40, 40)
        vp = self.view.viewport().rect()
        s = min(vp.width() / rect.width(), vp.height() / rect.height())
        s = max(min_scale, min(max_scale, s))
        self.view.resetTransform()
        self.view.scale(s, s)
        self.view.centerOn(rect.center())

    # ---- events from the map and sidebar
    def on_selection(self):
        if self.flush_panel_edits():
            QTimer.singleShot(0, self.refresh_all)
        ids = [i.qid for i in self.scene.selectedItems() if isinstance(i, QuestNode)]
        keep = [q for q in self.sel_set if q in ids]           # keep the order they were picked in
        self.sel_set = keep + [q for q in ids if q not in keep]
        self.selected = self.sel_set[0] if len(self.sel_set) == 1 else None
        self.refresh_panel()

    # ---- drag a line from a dot to a dot to connect quests
    def link_active(self):
        return self.link_drag is not None

    def link_start(self, node, port):
        self.cancel_link()
        want = PORT_MATCH[port]
        targets = []
        for n in self.nodes.values():
            if n is not node and want in n.ports:
                if self.store.resolve_connection(node.qid, port, n.qid, want):
                    n.target_port = want
                    targets.append((n, want))
            n.update()
        node.source_port = port
        node.update()
        line = QGraphicsPathItem()
        line.setZValue(20)
        self.scene.addItem(line)
        self.link_drag = {"node": node, "port": port, "targets": targets, "line": line, "hit": None}
        self.link_move(node.port_scene_pos(port))
        if targets:
            self.statusBar().showMessage("Drop the line on a green dot to connect.  Esc cancels.", 0)
        else:
            self.statusBar().showMessage("No quest in this chapter can be connected from this dot.", 4000)

    def link_move(self, spos):
        d = self.link_drag
        if d is None:
            return
        a = d["node"].port_scene_pos(d["port"])
        dir_a = PORT_DIR[d["port"]]
        best, best_dist = None, PORT_SNAP
        for n, tp in d["targets"]:
            pt = n.port_scene_pos(tp)
            dist = math.hypot(pt.x() - spos.x(), pt.y() - spos.y())
            if dist <= best_dist:
                best, best_dist = (n, tp), dist
        d["hit"] = best
        if best:
            b, dir_b = best[0].port_scene_pos(best[1]), PORT_DIR[best[1]]
            pen = QPen(QColor(TEAL), 2.5)
        else:
            b, dir_b = spos, dir_a * -1
            pen = QPen(QColor(AMBER), 2, Qt.PenStyle.DashLine)
        d["line"].setPen(pen)
        d["line"].setPath(port_curve(a, dir_a, b, dir_b))

    def link_drop(self, spos):
        d = self.link_drag
        if d is None:
            return
        self.link_move(spos)
        hit, src, port = d["hit"], d["node"].qid, d["port"]
        self.cancel_link()
        if hit is None:
            self.statusBar().showMessage("Not connected - drop the line on a green dot.", 4000)
            return
        r = self.store.connect(src, port, hit[0].qid, hit[1])
        if r is None:
            return
        kind, child, parent = r
        ct, pt = self.store.quests[child]["title"], self.store.quests[parent]["title"]
        if kind == "main":
            msg = '"%s" now requires "%s".' % (ct, pt)
        else:
            msg = '"%s" is now a side quest of "%s".' % (ct, pt)
        self.statusBar().showMessage(msg + "  (Ctrl+Z to undo)", 6000)
        self.schedule_refresh()

    def cancel_link(self):
        d = self.link_drag
        if d is None:
            return
        self.link_drag = None
        for n in self.nodes.values():
            n.target_port = n.source_port = None
            n.update()
        if d["line"].scene() is not None:
            self.scene.removeItem(d["line"])
        self.statusBar().clearMessage()

    def drag_moved(self, node, alt):
        """While a card is dragged: with Alt held, line it up with the nearest other card's
        column / row (the other selected cards move along) and show guide lines."""
        self.clear_guides()
        self._snap_axes = (False, False)
        if not alt:
            return
        moving = [n for n in self.nodes.values() if n.isSelected() or n is node]
        others = [(n.x(), n.y()) for n in self.nodes.values() if n not in moving]
        x, y, col, row = snap_to_neighbours(node.x(), node.y(), others)
        dx, dy = x - node.x(), y - node.y()
        if dx or dy:
            for n in moving:
                n.moveBy(dx, dy)
        self._snap_axes = (col is not None, row is not None)
        pen = QPen(QColor(AMBER), 1.4, Qt.PenStyle.DashLine)
        if col:
            cx = x + NODE_W / 2
            self.add_guide(cx, min(y, col[1]) - 16, cx, max(y, col[1]) + NODE_H + 16, pen)
        if row:
            cy = y + NODE_H / 2
            self.add_guide(min(x, row[0]) - 16, cy, max(x, row[0]) + NODE_W + 16, cy, pen)

    def add_guide(self, x1, y1, x2, y2, pen):
        g = QGraphicsLineItem(x1, y1, x2, y2)
        g.setPen(pen)
        g.setZValue(15)
        self.scene.addItem(g)
        self.guides.append(g)

    def clear_guides(self):
        for g in self.guides:
            if g.scene() is not None:
                self.scene.removeItem(g)
        self.guides = []

    def drag_finished(self, node):
        """A card was let go: snap every moved card to the grid (not on an axis Alt lined up)
        and save all their positions as one undo step."""
        self.clear_guides()
        sx, sy = self._snap_axes
        self._snap_axes = (False, False)
        changed = False
        for n in [n for n in self.nodes.values() if n.isSelected() or n is node]:
            x = n.x() if sx else round(n.x() / GRID) * GRID
            y = n.y() if sy else round(n.y() / GRID) * GRID
            x, y = int(round(x)), int(round(y))
            n.setPos(x, y)
            q = self.store.quests.get(n.qid)
            if q and (q["x"], q["y"]) != (x, y):
                q["x"], q["y"] = x, y
                changed = True
        if changed:
            self.commit()

    def on_chapter_selected(self, item, _prev=None):
        if item is None:
            return
        self.flush_panel_edits()
        self.cur = item.data(Qt.ItemDataRole.UserRole)
        self.selected = None
        self.refresh_scene()
        self.refresh_panel()
        self.center_view()
        ch = self.store.chapter(self.cur)
        self.chapter_label.setText("Chapter: " + (ch["name"] if ch else ""))

    def chapter_menu(self, pos):
        item = self.chap_list.itemAt(pos)
        if item is None:
            return
        cid = item.data(Qt.ItemDataRole.UserRole)
        ch = self.store.chapter(cid)
        if ch.get("special"):
            return
        users = [c["id"] for c in self.store.chapters if not c.get("special")]
        i = users.index(cid)
        menu = QMenu(self)
        a_ren = menu.addAction("Rename chapter\tF2")
        menu.addSeparator()
        a_up = menu.addAction("Move up\tAlt+Up")
        a_down = menu.addAction("Move down\tAlt+Down")
        a_up.setEnabled(i > 0)
        a_down.setEnabled(i < len(users) - 1)
        menu.addSeparator()
        a_del = menu.addAction("Delete chapter and its quests")
        chosen = menu.exec(self.chap_list.mapToGlobal(pos))
        if chosen is a_ren:
            self.rename_chapter(cid)
        elif chosen in (a_up, a_down):
            self.move_chapter(cid, i + (-1 if chosen is a_up else 1))
        elif chosen is a_del:
            if QMessageBox.question(self, "Delete chapter", "Delete '%s' and all its quests?" % ch["name"]) \
                    == QMessageBox.StandardButton.Yes:
                self.store.delete_chapter(cid)
                if self.cur == cid:
                    self.cur = INBOX
                    self.selected = None
                self.schedule_refresh()

    def rename_chapter(self, cid):
        ch = self.store.chapter(cid)
        if ch is None or ch.get("special"):
            self.statusBar().showMessage("Inbox and Loose quests can't be renamed.", 3000)
            return
        name, ok = QInputDialog.getText(self, "Rename chapter", "Name:", text=ch["name"])
        if ok and self.store.rename_chapter(cid, name):
            self.schedule_refresh()

    def move_chapter(self, cid, to):
        """to: position among your own chapters (0 = first, under the Inbox). One undo step."""
        self.flush_panel_edits()
        if self.store.move_chapter(cid, to):
            self.schedule_refresh()

    def on_chapter_moved(self, frm, to):
        """Dragged (or Alt+arrow) in the list: rows -> position among the user chapters."""
        cid = self.chap_list.item(frm).data(Qt.ItemDataRole.UserRole)
        target = self.chap_list.item(to).data(Qt.ItemDataRole.UserRole)
        users = [c["id"] for c in self.store.chapters if not c.get("special")]
        if cid in users and target in users:
            self.move_chapter(cid, users.index(target))

    def set_chapters_folded(self, folded, save=True):
        """Fold the CHAPTERS column to a thin strip (the map gets the width), or bring it back."""
        folded = bool(folded)
        self.side.setVisible(not folded)
        self.side_strip.setVisible(folded)
        if save:
            self.settings.set("chapters_folded", folded)
            self.settings.save()

    def add_chapter(self):
        name, ok = QInputDialog.getText(self, "New chapter", "Chapter name:")
        if ok and name.strip():
            self.cur = self.store.add_chapter(name.strip())
            self.selected = None
            self.schedule_refresh()

    def chapter_add_menu(self):
        m = QMenu(self)
        m.setToolTipsVisible(True)
        m.addAction("Empty chapter...", self.add_chapter)
        m.addSeparator()
        head = m.addAction("From a template:")
        head.setEnabled(False)
        for tpl in TEMPLATES:
            a = m.addAction("   " + tpl["name"], lambda tpl=tpl: self.add_from_template(tpl))
            a.setToolTip(tpl["description"])
        m.exec(self.b_chap.mapToGlobal(self.b_chap.rect().topLeft()) - QPoint(0, m.sizeHint().height()))

    def add_from_template(self, tpl):
        name = self.ask("New chapter from template", "Chapter name:", text=tpl["name"])
        if not name:
            return
        self.flush_panel_edits()
        self.cur = self.store.add_template(tpl, name)
        self.selected = None
        self.commit()                       # one undo step removes the whole questline
        self.refresh_all()
        self.zoom_to_fit()
        self.statusBar().showMessage('Added "%s" from a template: %d quests.  Ctrl+Z removes it.'
                                     % (name, len(self.store.chapter_quests(self.cur))), 8000)

    # ---- context menus on the map
    def ask(self, title, label="Title:", text=""):
        t, ok = QInputDialog.getText(self, title, label, text=text)
        return t.strip() if ok and t.strip() else None

    def show_context(self, item, gpos, spos):
        menu = QMenu(self)
        acts = {}

        def add(text, fn, parent=menu):
            a = parent.addAction(text)
            acts[a] = fn
            return a

        if isinstance(item, QuestNode) and item.isSelected() and self.several():
            self.bulk_menu(menu, add)
        elif isinstance(item, QuestNode):
            self.quest_menu(menu, add, item.qid)
        elif isinstance(item, Edge):
            a, b = item.src.qid, item.dst.qid
            if item.kind == "main":
                add("Insert quest here", lambda: self.insert_here(a, b))
                add("Remove this link", lambda: self.unlink(a, b))
            else:
                add("Detach side quest (make it a main quest)", lambda: self.detach_side(b))
        else:
            add("New quest here", lambda: self.new_quest_at(spos.x(), spos.y()))
            add("Quick add to Inbox\tCtrl+N", self.quick_add)
            if self.clip or QGuiApplication.clipboard().text().strip():
                add("Paste here\tCtrl+V", lambda: self.paste(
                    (round(spos.x() / GRID) * GRID, round(spos.y() / GRID) * GRID)))
        if acts:
            chosen = menu.exec(gpos)
            if chosen in acts:
                acts[chosen]()

    # Both quest menus follow the same order, so things are always in the same place:
    #   1. complete / reopen
    #   2. the properties (deadline, reminder, importance, category, flags), each a submenu
    #      whose title shows the current value
    #   3. structure: add quests, links, arrange, move to chapter
    #   4. clipboard, then delete
    def quest_menu(self, menu, add, qid):
        st = self.store
        q = st.quests[qid]
        if q["done"]:
            add("Reopen quest\tSpace", lambda: self.set_done(qid, False))
        elif st.status(qid) != "locked":
            add("Mark complete\tSpace", lambda: self.set_done(qid, True))
        else:
            a = menu.addAction("Locked: waits for unfinished quests")
            a.setEnabled(False)
        menu.addSeparator()
        sub = menu.addMenu("Deadline: " + st.due_label(qid) if q["due"] else "Deadline")
        for label, d in quick_dates():
            add("%s\t%s" % (label, d.strftime("%d.%m")),
                lambda d=d: self.set_due(qid, d.isoformat(), q["due_time"]), sub)
        sub.addSeparator()
        add("Pick date and time...\tD", lambda: self.pick_deadline(qid), sub)
        if q["due"]:
            add("Remove deadline", lambda: self.set_due(qid, ""), sub)
        sub = menu.addMenu("Reminder: " + st.short_stamp(q["remind_at"])
                           if st.reminder_waiting(qid) else "Remind me")
        self.fill_remind_menu(sub, [qid], add)
        sub = menu.addMenu("Importance: " + IMPORTANCE[q["importance"]])
        for i, name in enumerate(IMPORTANCE):
            a = add("%s\t%d" % (name, i + 1), lambda i=i: self.set_importance(qid, i), sub)
            a.setCheckable(True)
            a.setChecked(i == q["importance"])
        self.category_menu(menu, add, [qid])
        sub = menu.addMenu("Mark as")
        if not q["done"]:
            a = add("Needs input from someone else", lambda: self.set_waiting(qid, not q["waiting"]), sub)
            a.setCheckable(True)
            a.setChecked(q["waiting"])
        a = add("Jira task\tJ", lambda: self.set_jira(qid, not q["jira"]), sub)
        a.setCheckable(True)
        a.setChecked(q["jira"])
        if q["jira"]:
            add("Open Jira link" if q["jira_url"] else "Add Jira link...",
                lambda: self.open_jira(qid), sub)
        menu.addSeparator()
        sub = menu.addMenu("Add quest")
        if q["kind"] == "main":
            add("Next quest  →", lambda: self.add_with_title(st.add_next, qid, "Next quest"), sub)
            add("Required sub-quest  ←", lambda: self.add_with_title(st.add_required, qid, "Required sub-quest"), sub)
        add("Side quest  ↓", lambda: self.add_with_title(st.add_side, qid, "Side quest"), sub)
        if q["kind"] == "main":
            self.links_menu(menu, add, [qid])
        else:
            add("Make it a main quest", lambda: self.detach_side(qid))
        self.chapter_move_menu(menu, add, [qid], q["chapter"])
        menu.addSeparator()
        add("Copy\tCtrl+C", lambda: self.copy_selected([qid]))
        add("Cut\tCtrl+X", lambda: self.cut_selected([qid]))
        add("Duplicate\tCtrl+D", lambda: self.duplicate_selected([qid]))
        menu.addSeparator()
        add("Delete quest\tDel", lambda: self.delete_quest(qid))

    def bulk_menu(self, menu, add):
        """Right-click on one of several selected quests: every choice applies to all of them."""
        st, ids = self.store, self.sel_ids()
        qs = [st.quests[i] for i in ids]
        head = menu.addAction("%d quests selected" % len(ids))
        head.setEnabled(False)
        if not all(q["done"] for q in qs):
            add("Complete all\tSpace", lambda: self.complete_or_reopen([i for i in ids if not st.quests[i]["done"]]))
        if any(q["done"] for q in qs):
            add("Reopen all", lambda: self.set_all(lambda i: st.set_done(i, False), ids))
        menu.addSeparator()
        sub = menu.addMenu("Deadline")
        for label, d in quick_dates():
            add("%s\t%s" % (label, d.strftime("%d.%m")),
                lambda d=d: self.set_all(lambda i: st.set_due(i, d.isoformat(), st.quests[i]["due_time"]), ids), sub)
        sub.addSeparator()
        add("Pick date and time...\tD", self.pick_deadline_selected, sub)
        if any(q["due"] for q in qs):
            add("Remove deadlines", lambda: self.set_all(lambda i: st.set_due(i, ""), ids), sub)
        sub = menu.addMenu("Remind me")
        self.fill_remind_menu(sub, ids, add)
        sub = menu.addMenu("Importance")
        for i, name in enumerate(IMPORTANCE):
            add("%s\t%d" % (name, i + 1), lambda i=i: self.set_all(lambda q: st.set_importance(q, i), ids), sub)
        self.category_menu(menu, add, ids)
        sub = menu.addMenu("Mark as")
        a = add("Need input from someone else", lambda: self.toggle_flag_selected("waiting", ids), sub)
        a.setCheckable(True)
        a.setChecked(all(q["waiting"] for q in qs))
        a = add("Jira tasks\tJ", lambda: self.toggle_flag_selected("jira", ids), sub)
        a.setCheckable(True)
        a.setChecked(all(q["jira"] for q in qs))
        menu.addSeparator()
        if any(q["kind"] == "main" for q in qs):
            self.links_menu(menu, add, [i for i in ids if st.quests[i]["kind"] == "main"])
        sub = menu.addMenu("Arrange")
        add("Align in a row", lambda: self.align_selected("row", ids), sub)
        add("Align in a column", lambda: self.align_selected("column", ids), sub)
        if len(ids) >= 3:
            add("Space evenly", lambda: self.align_selected("even", ids), sub)
        self.chapter_move_menu(menu, add, ids, self.cur, many=True)
        menu.addSeparator()
        add("Copy\tCtrl+C", lambda: self.copy_selected(ids))
        add("Cut\tCtrl+X", lambda: self.cut_selected(ids))
        add("Duplicate\tCtrl+D", lambda: self.duplicate_selected(ids))
        menu.addSeparator()
        add("Delete %d quests\tDel" % len(ids), lambda: self.delete_many(ids))

    def category_menu(self, menu, add, ids):
        st = self.store
        names = {st.quests[i]["category"] for i in ids}
        cur = names.pop() if len(names) == 1 else None
        sub = menu.addMenu("Category: " + cur if cur else "Category")
        opts = [("No category", "", None)] + [(c["name"], c["name"], c["color"]) for c in st.categories]
        for text, name, color in opts:
            a = add(text, lambda n=name: self.set_all(
                lambda i: st.quests[i].__setitem__("category", n), ids), sub)
            if color:
                a.setIcon(swatch(color))
            if len(ids) == 1:
                a.setCheckable(True)
                a.setChecked(name == cur)

    def chapter_move_menu(self, menu, add, ids, here, many=False):
        others = [c for c in self.store.user_chapters_in_order() if c["id"] != here]
        if not others:
            return
        sub = menu.addMenu("Move to chapter")
        for c in others:
            if many:
                add(c["name"], lambda c=c: self.move_many(ids, c["id"]), sub)
            else:
                add(c["name"], lambda c=c: self.move(ids[0], c["id"]), sub)

    def link_line(self, other, here_cid):
        """'○ Title · Chapter' for menus and the panel (the chapter only if it is another one)."""
        st = self.store
        o = st.quests[other]
        mark = "✓" if o["done"] else "○"
        text = "%s  %s" % (mark, o["title"])
        if o["chapter"] != here_cid:
            text += "   · " + st.chapter_name(other)
        return text

    def links_menu(self, menu, add, ids):
        """'Links' submenu: add links (any chapter), go to or remove existing ones."""
        st = self.store
        one = len(ids) == 1
        n = len(st.waits_for(ids[0])) + len(st.blocks(ids[0])) if one else 0
        sub = menu.addMenu(link_icon(), "Links (%d)" % n if n else "Links")
        add(("Waits for...\tL" if one else "All wait for...\tL"), lambda: self.pick_links(ids, WAITS), sub)
        add("Make others wait for this..." if one else "Make others wait for these...",
            lambda: self.pick_links(ids, BLOCKS), sub)
        if not one:
            add("Chain them left to right", lambda: self.chain_selected(ids), sub)
            return
        qid = ids[0]
        here = st.quests[qid]["chapter"]
        waits, blocks = st.waits_for(qid), st.blocks(qid)
        if not waits and not blocks:
            return
        sub.addSeparator()
        go = sub.addMenu("Go to")
        rm = sub.addMenu("Remove link")
        for title, items, remove in (("Waits for", waits, lambda o: self.unlink(o, qid)),
                                     ("Blocks", blocks, lambda o: self.unlink(qid, o))):
            if not items:
                continue
            for m in (go, rm):
                h = m.addAction(title + ":")
                h.setEnabled(False)
            for o in items:
                line = "   " + self.link_line(o, here)
                add(line, lambda o=o: self.open_quest(o), go)
                add(line, lambda o=o, remove=remove: remove(o), rm)

    def add_with_title(self, fn, qid, default):
        t = self.ask("New quest", text=default)
        if t:
            new = fn(qid, t)
            self.selected = new
            self.schedule_refresh()

    def insert_here(self, a, b):
        t = self.ask("Insert quest", text="New quest")
        if t:
            self.selected = self.store.insert_between(a, b, t)
            self.schedule_refresh()

    def link(self, qid, dep):
        if self.store.link(qid, dep):
            self.schedule_refresh()

    def unlink(self, dep, qid):
        self.store.unlink(dep, qid)
        self.schedule_refresh()

    def link_targets(self, ids=None):
        """Main quests among ids (default: the selection)."""
        ids = self.sel_ids() if ids is None else ids
        return [i for i in ids if i in self.store.quests and self.store.quests[i]["kind"] == "main"]

    def pick_links(self, ids=None, mode=WAITS):
        """Pick quests from any chapter: the given quests wait for them (WAITS), or they wait
        for the given quests (BLOCKS)."""
        self.flush_panel_edits()
        ids = self.link_targets(ids)
        if not ids:
            self.statusBar().showMessage("Select a main quest first (side quests can't wait for others).", 4000)
            return 0
        picked = links_ui.pick_links(self, self.store, ids, mode, self.cur)
        if not picked:
            return 0
        if mode == WAITS:
            n = self.store.link_many(ids, picked)
        else:
            n = self.store.link_many(picked, ids)
        if n:
            self.schedule_refresh()
        return n

    def chain_selected(self, ids=None):
        """Each selected main quest waits for the one on its left (top first on a tie)."""
        st = self.store
        ids = sorted(self.link_targets(ids), key=lambda i: (st.quests[i]["x"], st.quests[i]["y"]))
        n = sum(st.link_many([b], [a]) for a, b in zip(ids, ids[1:]))
        if n:
            self.schedule_refresh()
        return n

    def link_badge(self, qid, gpos=None):
        """Click on a card's link badge: jump to the linked quest in another chapter
        (a small menu if there are several)."""
        st = self.store
        if qid not in st.quests:
            return
        waits, blocks = st.outside_links(qid)
        items = [("Waits for", o) for o in waits] + [("Blocks", o) for o in blocks]
        if not items:
            return
        if len(items) == 1:
            self.open_quest(items[0][1])
            return
        menu = QMenu(self)
        acts = {}
        here = st.quests[qid]["chapter"]
        last = None
        for kind, o in items:
            if kind != last:
                h = menu.addAction(kind + ":")
                h.setEnabled(False)
                last = kind
            acts[menu.addAction("   " + self.link_line(o, here))] = o
        chosen = menu.exec(gpos or QCursor.pos())
        if chosen in acts:
            self.open_quest(acts[chosen])

    def refresh_links(self, q):
        """The 'Waits for' / 'Blocks' lines in the panel."""
        lay = self.links_rows
        while lay.count():
            it = lay.takeAt(0)
            if it.widget() is not None:
                it.widget().deleteLater()
        st, qid = self.store, q["id"]
        waits, blocks = st.waits_for(qid), st.blocks(qid)
        if not waits:
            none = QLabel("nothing: it can be done any time")
            none.setObjectName("muted")
            lay.addWidget(none)
        for o in waits:
            lay.addWidget(self.link_row(o, q["chapter"], lambda o=o: self.unlink(o, qid),
                                        "Stop waiting for this quest"))
        if blocks:
            h = QLabel("BLOCKS")
            h.setObjectName("h")
            parts.label(h, "blocks_list", "These quests wait for this one")
            lay.addWidget(h)
            for o in blocks:
                lay.addWidget(self.link_row(o, q["chapter"], lambda o=o: self.unlink(qid, o),
                                            "That quest stops waiting for this one"))

    def link_row(self, other, here_cid, remove, remove_tip):
        st = self.store
        row = QWidget()
        row.setObjectName("linkRow")
        h = QHBoxLayout(row)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(2)
        full = self.link_line(other, here_cid)
        jump = QPushButton()
        jump.setObjectName("linkJump")
        o = st.quests[other]
        jump.setProperty("done", bool(o["done"]))
        jump.setText(jump.fontMetrics().elidedText(full, Qt.TextElideMode.ElideRight, 220))
        jump.setToolTip("%s\n%s · %s\nClick to go there" % (
            o["title"], st.chapter_name(other), "done" if o["done"] else STATUS_STYLE[st.status(other)][2]))
        jump.clicked.connect(lambda: self.open_quest(other))
        x = QPushButton("✕")
        x.setObjectName("linkX")
        x.setToolTip(remove_tip)
        x.clicked.connect(lambda _c=False: remove())
        h.addWidget(jump, 1)
        h.addWidget(x)
        return row

    def move(self, qid, cid):
        self.store.move_to_chapter(qid, cid)
        self.selected = None
        self.schedule_refresh()

    def new_quest_at(self, x, y):
        t = self.ask("New quest")
        if t:
            x, y = round(x / GRID) * GRID, round(y / GRID) * GRID
            self.selected = self.store.add_quest(self.cur, t, x, y)
            self.schedule_refresh()

    def new_quest_here(self):
        t = self.ask("New quest")
        if t:
            self.selected = self.store.add_quest(self.cur, t, 0, self.store.next_free_row(self.cur))
            self.schedule_refresh()

    def quick_add(self):
        t = self.ask("Quick add", "What popped up? (goes to your Inbox)")
        if t:
            self.store.add_to_inbox(t)
            self.schedule_refresh()

    # ---- category / waiting
    def set_category(self, qid, name):
        self.store.quests[qid]["category"] = name
        self.schedule_refresh()

    def set_waiting(self, qid, flag):
        q = self.store.quests[qid]
        q["waiting"] = flag
        if not flag:
            q["waiting_on"] = ""
        self.schedule_refresh()

    def on_category_chosen(self, index):
        q = self.current_quest()
        if not q:
            return
        val = self.cat_combo.itemData(index)
        if val == "__new__":
            name = self.ask("New category", "Category name:")
            if not name:
                self.refresh_panel()        # put the box back to the real value
                return
            val = self.store.add_category(name)
        self.set_category(q["id"], val or "")

    def on_wait_clicked(self, checked):
        q = self.current_quest()
        if q:
            self.set_waiting(q["id"], checked)

    def on_wait_edited(self):
        q = self.store.quests.get(self.panel_qid)
        if q and not self._loading:
            t = self.wait_edit.text().strip()
            if t != q["waiting_on"]:
                q["waiting_on"] = t
                self.schedule_refresh()

    # ---- Jira flag and link
    def set_jira(self, qid, flag):
        if qid in self.store.quests:
            self.store.set_jira(qid, flag)
            self.schedule_refresh()

    def jira_key(self):
        """J on the map: switch the Jira flag of the selected quest(s)."""
        if self.several():
            on = self.toggle_flag_selected("jira")
            self.statusBar().showMessage("%d quests are %s Jira tasks"
                                         % (len(self.sel_ids()), "now" if on else "no longer"), 3000)
            return
        q = self.current_quest()
        if q is None:
            self.statusBar().showMessage("Select a quest first.", 3000)
            return
        self.set_jira(q["id"], not q["jira"])
        self.statusBar().showMessage('"%s" is %s a Jira task' % (q["title"], "now" if q["jira"] else "no longer"), 3000)

    def on_jira_clicked(self, checked):
        q = self.current_quest()
        if q:
            self.set_jira(q["id"], checked)

    def on_jira_typed(self, text):
        self._jira_typed = True
        self.check_jira_text(text)

    def check_jira_text(self, text):
        """Red outline while the link box holds something that is not a web address."""
        bad = bool(text.strip()) and not valid_url(text)
        self.jira_edit.setStyleSheet("border:1px solid %s;" % RED if bad else "")
        self.jira_edit.setToolTip(parts.tip("jira_link_box", "Not a web address. It must start with "
                                            "http:// or https://" if bad else "Web address of the "
                                            "Jira task. Ctrl+click “| J” on the card to open it"))

    def on_jira_edited(self):
        q = self.store.quests.get(self.panel_qid)
        if q is None or self._loading:
            return
        u = self.jira_edit.text().strip()
        if u == q["jira_url"]:
            return
        if u and not valid_url(u):
            self.statusBar().showMessage("Jira link not saved: it must start with http:// or https://", 5000)
            return
        self.store.set_jira_url(q["id"], u)
        self._jira_typed = False
        self.schedule_refresh()

    def open_jira(self, qid):
        """Open the quest's Jira link in the web browser; without a link, ask for one first."""
        q = self.store.quests.get(qid)
        if q is None:
            return
        url = q["jira_url"]
        if not url:
            while True:
                text, ok = QInputDialog.getText(self, "Jira link", '"%s" has no Jira link yet.\n'
                                                "Paste the address of the Jira task:" % q["title"])
                if not ok or not text.strip():
                    return
                if valid_url(text):
                    break
                QMessageBox.warning(self, "Jira link", "That is not a web address.\n"
                                    "It must start with http:// or https://")
            url = text.strip()
            self.store.set_jira_url(qid, url)
            self.schedule_refresh()
        self.statusBar().showMessage("Opening " + url, 4000)
        if not self.open_url(QUrl(url)):
            QMessageBox.warning(self, "Jira link", "Windows could not open:\n" + url)

    def open_url(self, qurl):           # replaced in tests so no real browser starts
        return QDesktopServices.openUrl(qurl)

    # ---- detail panel actions
    def current_quest(self):
        return self.store.quests.get(self.selected)

    def set_done(self, qid, done):
        self.store.set_done(qid, done)
        self.schedule_refresh()

    # ---- deadlines and importance
    def pick_deadline(self, qid):
        q = self.store.quests.get(qid)
        if q is None:
            self.statusBar().showMessage("Select a quest first.", 3000)
            return
        res = ask_deadline(self, q)
        if res is not None:
            self.set_due(qid, *res)

    def set_due(self, qid, date_str, time_str=""):
        self.store.set_due(qid, date_str, time_str)
        self.schedule_refresh()

    def set_importance(self, qid, level):
        if qid in self.store.quests:
            self.store.set_importance(qid, level)
            self.schedule_refresh()

    def on_importance_chosen(self, index):
        q = self.current_quest()
        if q:
            self.set_importance(q["id"], index)

    def importance_key(self, level):
        """Keys 1-4 on the map: Low / Normal / High / Critical for the selected quest(s)."""
        if self.several():
            self.set_all(lambda i: self.store.set_importance(i, level))
            self.statusBar().showMessage("Importance of %d quests: %s"
                                         % (len(self.sel_ids()), IMPORTANCE[level]), 3000)
            return
        q = self.current_quest()
        if q is None:
            self.statusBar().showMessage("Select a quest first.", 3000)
            return
        self.set_importance(q["id"], level)
        self.statusBar().showMessage('Importance of "%s": %s' % (q["title"], IMPORTANCE[level]), 3000)

    def detach_side(self, qid):
        self.store.detach_side(qid)
        self.schedule_refresh()

    def toggle_selected_done(self):
        """Space on the map: complete / reopen the selected quest(s)."""
        if self.several():
            self.complete_or_reopen(self.sel_ids())
            return
        q = self.current_quest()
        if q is None:
            self.statusBar().showMessage("Select a quest first, then press Space.", 3000)
            return
        if not q["done"] and self.store.status(q["id"]) == "locked":
            self.statusBar().showMessage("Locked - finish the quests it requires first.", 3000)
            return
        self.set_done(q["id"], not q["done"])
        self.statusBar().showMessage(('Completed "%s".' if q["done"] else 'Reopened "%s".') % q["title"], 3000)

    def toggle_complete(self):
        q = self.current_quest()
        if q:
            self.set_done(q["id"], not q["done"])

    def delete_quest(self, qid):
        if QMessageBox.question(self, "Delete quest", "Delete '%s'?" % self.store.quests[qid]["title"]) \
                == QMessageBox.StandardButton.Yes:
            self.store.delete_quest(qid)
            self.selected = None
            self.schedule_refresh()

    def delete_selected(self):
        ids = self.sel_ids()
        if len(ids) > 1:
            self.delete_many(ids)
        elif self.selected:
            self.delete_quest(self.selected)

    def delete_many(self, ids):
        if QMessageBox.question(self, "Delete quests", "Delete these %d quests?" % len(ids)) \
                != QMessageBox.StandardButton.Yes:
            return
        for qid in ids:
            self.store.delete_quest(qid)
        self.selected, self.sel_set = None, []
        self.schedule_refresh()
        self.statusBar().showMessage("Deleted %d quests.  (Ctrl+Z to undo)" % len(ids), 5000)

    # ---- several quests selected: edits apply to all of them, as one undo step
    def sel_ids(self):
        return [qid for qid in self.sel_set if qid in self.store.quests]

    def several(self):
        return len(self.sel_ids()) > 1

    def set_all(self, fn, ids=None):
        for qid in (ids if ids is not None else self.sel_ids()):
            fn(qid)
        self.schedule_refresh()

    def toggle_flag_selected(self, key, ids=None):
        """Switch "waiting" or "jira" for all: on unless every one already has it.
        Returns the new value."""
        ids = ids if ids is not None else self.sel_ids()
        if not ids:
            return False
        flag = not all(self.store.quests[i][key] for i in ids)

        def one(qid):
            if key == "jira":
                self.store.set_jira(qid, flag)
            else:
                q = self.store.quests[qid]
                q["waiting"] = flag
                if not flag:
                    q["waiting_on"] = ""
        self.set_all(one, ids)
        return flag

    def complete_or_reopen(self, ids):
        qs = [self.store.quests[i] for i in ids]
        if all(q["done"] for q in qs):
            self.set_all(lambda i: self.store.set_done(i, False), ids)
            self.statusBar().showMessage("Reopened %d quests." % len(ids), 3000)
            return
        locked = self.store.complete_many(ids)
        self.schedule_refresh()
        done = len([q for q in qs if q["done"]])
        msg = "Completed %d quests." % done
        if locked:
            msg += "  %d stay locked: they need other quests first." % len(locked)
        self.statusBar().showMessage(msg + "  (Ctrl+Z to undo)", 5000)

    def pick_deadline_selected(self):
        """D on the map / the panel's deadline button: one deadline for the selected quest(s)."""
        ids = self.sel_ids()
        if len(ids) <= 1:
            self.pick_deadline(self.selected)
            return
        qs = [self.store.quests[i] for i in ids]
        same = len({(q["due"], q["due_time"]) for q in qs}) == 1
        first = next((q for q in qs if q["due"]), qs[0])
        proxy = {"title": "%d quests" % len(ids), "due": first["due"],
                 "due_time": first["due_time"] if same else ""}
        res = ask_deadline(self, proxy)
        if res is not None:
            self.set_all(lambda i: self.store.set_due(i, *res), ids)

    def refresh_multi(self):
        ids = self.sel_ids()
        qs = [self.store.quests[i] for i in ids]
        self._loading = True
        self.stack.setCurrentIndex(2)
        self.m_head.setText("%d QUESTS SELECTED" % len(qs))
        names = ["• " + (q["title"] if len(q["title"]) <= 42 else q["title"][:40] + "…") for q in qs[:6]]
        if len(qs) > 6:
            names.append("… and %d more" % (len(qs) - 6))
        self.m_names.setText("\n".join(names))

        cats = {q["category"] for q in qs}
        self.m_cat.clear()
        if len(cats) > 1:
            self.m_cat.addItem("Category: mixed", "__mixed__")
        self.m_cat.addItem("No category", "")
        for c in self.store.categories:
            self.m_cat.addItem(swatch(c["color"]), c["name"], c["name"])
        self.m_cat.addItem("+ New category...", "__new__")
        self.m_cat.setCurrentIndex(0 if len(cats) > 1 else max(0, self.m_cat.findData(cats.pop())))

        levels = {q["importance"] for q in qs}
        self.m_imp.clear()
        if len(levels) > 1:
            self.m_imp.addItem("Mixed", None)
        for i, name in enumerate(IMPORTANCE):
            self.m_imp.addItem(name, i)
        self.m_imp.setCurrentIndex(0 if len(levels) > 1 else self.m_imp.findData(levels.pop()))

        dues = {(q["due"], q["due_time"]) for q in qs}
        if len(dues) > 1:
            self.m_due.setText("Deadlines: mixed")
            self.m_due.setStyleSheet("color:%s;" % MUTED)
        else:
            self.refresh_due_button(qs[0], self.m_due)

        for box, key in ((self.m_wait, "waiting"), (self.m_jira, "jira")):
            n = sum(1 for q in qs if q[key])
            box.setTristate(0 < n < len(qs))
            box.setCheckState(Qt.CheckState.PartiallyChecked if 0 < n < len(qs) else
                              Qt.CheckState.Checked if n else Qt.CheckState.Unchecked)
        self.m_complete.setText("Reopen all" if all(q["done"] for q in qs) else "Complete all")
        self._loading = False

    def on_multi_category(self, index):
        val = self.m_cat.itemData(index)
        if val == "__mixed__" or self._loading:
            return
        if val == "__new__":
            val = self.ask("New category", "Category name:")
            if not val:
                self.refresh_panel()
                return
            val = self.store.add_category(val)
        self.set_all(lambda i: self.store.quests[i].__setitem__("category", val or ""))

    def on_multi_importance(self, index):
        level = self.m_imp.itemData(index)
        if level is not None and not self._loading:
            self.set_all(lambda i: self.store.set_importance(i, level))

    def select_all(self):
        """Ctrl+A on the map: every quest in this chapter."""
        self.scene.blockSignals(True)
        for n in self.nodes.values():
            n.setSelected(True)
        self.scene.blockSignals(False)
        self.on_selection()

    def align_selected(self, how, ids=None):
        ids = ids if ids is not None else self.sel_ids()
        cards = {i: (self.store.quests[i]["x"], self.store.quests[i]["y"]) for i in ids}
        fn = {"row": align_row, "column": align_column, "even": space_evenly}[how]
        for qid, (x, y) in fn(cards).items():
            self.store.quests[qid]["x"], self.store.quests[qid]["y"] = x, y
        self.schedule_refresh()

    def move_many(self, ids, cid):
        self.store.move_many(ids, cid)
        self.selected, self.sel_set = None, []
        self.schedule_refresh()
        ch = self.store.chapter(cid)
        self.statusBar().showMessage('Moved %d quests to "%s".' % (len(ids), ch["name"] if ch else ""), 5000)

    # ---- copy, cut, paste, duplicate
    def with_side_quests(self, ids):
        """The quests plus the side quests hanging under them (they belong together)."""
        out = list(ids)
        for qid in ids:
            out += [s for s in sorted(self.store.side_tree(qid)) if s not in out]
        return out

    def copy_selected(self, ids=None):
        ids = self.with_side_quests(ids if ids is not None else self.sel_ids())
        if not ids:
            self.statusBar().showMessage("Select a quest first.", 3000)
            return False
        self.clip = self.store.copy_quests(ids)
        self.clip_text = "\n".join(q["title"] for q in self.clip)
        QGuiApplication.clipboard().setText(self.clip_text)     # titles, for an email or Jira
        self.statusBar().showMessage("Copied %d quest%s.  Ctrl+V pastes (in any chapter)."
                                     % (len(ids), "" if len(ids) == 1 else "s"), 4000)
        return True

    def cut_selected(self, ids=None):
        ids = self.with_side_quests(ids if ids is not None else self.sel_ids())
        if not self.copy_selected(ids):
            return
        for qid in ids:
            self.store.delete_quest(qid)
        self.selected, self.sel_set = None, []
        self.schedule_refresh()
        self.statusBar().showMessage("Cut %d quest%s.  Ctrl+V pastes them, Ctrl+Z undoes."
                                     % (len(ids), "" if len(ids) == 1 else "s"), 5000)

    def paste_pos(self):
        """Where pasted quests go: the mouse position on the map, else the middle of the view."""
        vp = self.view.viewport()
        pt = vp.mapFromGlobal(QCursor.pos())
        if not vp.rect().contains(pt):
            pt = vp.rect().center()
        sp = self.view.mapToScene(pt)
        return round(sp.x() / GRID) * GRID, round(sp.y() / GRID) * GRID

    def paste(self, at=None):
        """Ctrl+V on the map: quests copied here, or one new quest per line of text copied
        somewhere else (an email, a list)."""
        text = QGuiApplication.clipboard().text().replace("\r\n", "\n")
        x, y = at if at is not None else self.paste_pos()
        if self.clip and (not text.strip() or text == self.clip_text):
            new = self.store.paste_quests(self.cur, self.clip, x, y)
            what = "quests" if len(new) > 1 else "quest"
        else:
            titles = text_to_titles(text)
            if not titles:
                self.statusBar().showMessage("Nothing to paste: copy quests or some lines of text first.", 4000)
                return
            if len(titles) > 15 and QMessageBox.question(
                    self, "Paste", "Make %d new quests, one per line?" % len(titles))                     != QMessageBox.StandardButton.Yes:
                return
            new = [self.store.add_quest(self.cur, t, x, y + i * (NODE_H + 30))
                   for i, t in enumerate(titles)]
            what = "quests from the text" if len(new) > 1 else "quest from the text"
        self.selected = new[0] if len(new) == 1 else None
        self.sel_set = new
        self.schedule_refresh()
        self.statusBar().showMessage("Pasted %d %s.  (Ctrl+Z to undo)" % (len(new), what), 5000)

    def duplicate_selected(self, ids=None):
        """Ctrl+D: copies of the selected quests right below them (the clipboard is untouched)."""
        ids = self.with_side_quests(ids if ids is not None else self.sel_ids())
        if not ids:
            self.statusBar().showMessage("Select a quest first.", 3000)
            return
        items = self.store.copy_quests(ids)
        x = min(q["x"] for q in items)
        y = max(q["y"] for q in items) + NODE_H + 30
        new = self.store.paste_quests(self.cur, items, x, y)
        self.selected = new[0] if len(new) == 1 else None
        self.sel_set = new
        self.schedule_refresh()
        self.statusBar().showMessage("Duplicated %d quest%s.  (Ctrl+Z to undo)"
                                     % (len(new), "" if len(new) == 1 else "s"), 4000)

    def on_title_edited(self):
        q = self.store.quests.get(self.panel_qid)
        if q and not self._loading:
            t = self.title_edit.text().strip()
            if t and t != q["title"]:
                q["title"] = t
                self.schedule_refresh()

    def on_desc_changed(self):
        q = self.store.quests.get(self.panel_qid)
        if q and not self._loading:
            q["desc"] = self.desc_edit.toPlainText()
            self.desc_timer.start()         # restarts the pause timer on every keystroke

    def add_subtask(self):
        q = self.current_quest()
        t = self.sub_add.text().strip()
        if q and t:
            q["subtasks"].append({"text": t, "done": False})
            self.sub_add.clear()
            self.schedule_refresh()

    def task_changed(self, row):
        """After a task edit: keep that task selected, record one undo step, redraw."""
        self._task_row = row
        self.schedule_refresh()

    def on_task_toggled(self, row, done):
        q = self.current_quest()
        if q and 0 <= row < len(q["subtasks"]):
            q["subtasks"][row]["done"] = bool(done)
            self.task_changed(row)

    def on_task_renamed(self, row, text):
        q = self.current_quest()
        if q and 0 <= row < len(q["subtasks"]) and text:
            q["subtasks"][row]["text"] = text
            self.task_changed(row)

    def on_task_moved(self, frm, to):
        q = self.current_quest()
        if q and self.store.move_task(q, frm, to):
            self.task_changed(to)

    def on_task_deleted(self, row):
        q = self.current_quest()
        if q and 0 <= row < len(q["subtasks"]):
            del q["subtasks"][row]
            self.task_changed(min(row, len(q["subtasks"]) - 1))

    def subtask_menu(self, pos):
        item = self.sub_list.itemAt(pos)
        q = self.current_quest()
        if item is None or q is None:
            return
        row = self.sub_list.row(item)
        n = len(q["subtasks"])
        menu = QMenu(self)
        done = q["subtasks"][row]["done"]
        a_tick = menu.addAction("Mark not done\tSpace" if done else "Mark done\tSpace")
        a_ren = menu.addAction("Rename\tF2")
        menu.addSeparator()
        a_up = menu.addAction("Move up\tAlt+Up")
        a_down = menu.addAction("Move down\tAlt+Down")
        a_up.setEnabled(row > 0)
        a_down.setEnabled(row < n - 1)
        menu.addSeparator()
        a_del = menu.addAction("Delete task\tDel")
        chosen = menu.exec(self.sub_list.mapToGlobal(pos))
        if chosen is a_tick:
            self.on_task_toggled(row, not done)
        elif chosen is a_ren:
            self.sub_list.rename(row)
        elif chosen is a_up:
            self.on_task_moved(row, row - 1)
        elif chosen is a_down:
            self.on_task_moved(row, row + 1)
        elif chosen is a_del:
            self.on_task_deleted(row)
