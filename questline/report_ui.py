"""The export window (Phase 13): your name and the folder, then save the Excel report. Not
modal, so it can also open by itself from the end-of-day window.

From v0.23.5 the report has the chapters ticked in Share... (the same ones that are shared,
locked, for the team report); the window has a Share... button to change them."""
import os
import datetime

from PySide6.QtCore import Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QLineEdit,
                               QListWidget, QListWidgetItem, QFileDialog, QMessageBox)

from . import parts, report
from .theme import AMBER, DANGER, OK_TEXT

CID = Qt.ItemDataRole.UserRole
NEEDS_OPENPYXL = ("Saving the Excel report needs the openpyxl library, which isn't installed "
                  "in this Python yet. See “Installing openpyxl” in README.md.")


def remembered_folder(settings):
    return settings.get("report_folder") or ""


def share_skip(store, settings):
    """The chapters left out of the report: all but the ones ticked in Share... (v0.23.5)."""
    shared = set(settings.get("team_share"))
    return [cid for cid, _ in report.chapter_choices(store) if cid not in shared]


def shared_chapters(store, settings):
    shared = set(settings.get("team_share"))
    return [(cid, name) for cid, name in report.chapter_choices(store) if cid in shared]


def save_report(store, settings, now=None):
    """The end-of-day export: same folder, chapters and name as last time; replaces that
    day's file. Returns (path or None, message for the status bar)."""
    if not report.have_openpyxl():
        return None, "Excel report not saved: openpyxl isn't installed."
    folder = remembered_folder(settings)
    if not folder:
        return None, "Excel report not saved: no folder chosen yet."
    if not os.path.isdir(folder):
        return None, "Excel report not saved: the folder isn't available (%s)." % folder
    if not shared_chapters(store, settings):
        return None, "Excel report not saved: no chapters shared yet (Ctrl+E > Share...)."
    try:
        path = report.export(store, folder, settings.get("report_name"),
                             share_skip(store, settings), now)
    except OSError as e:
        return None, "Excel report not saved (%s). Is the file open in Excel?" % e.strerror
    except Exception as e:                  # v0.23.9: never stop the end of day over it
        return None, "Excel report not saved (%s)." % e
    return path, "Excel report saved: %s" % os.path.basename(path)


class ExportDialog(QDialog):
    exported = Signal(str)
    share_requested = Signal()              # v0.23.5: the window opens Share...

    def __init__(self, store, settings, now=None, parent=None, note="", now_fn=None):
        super().__init__(parent, Qt.WindowType.Window | Qt.WindowType.WindowStaysOnTopHint)
        self.store, self.settings = store, settings
        self.now = now or datetime.datetime.now()
        self.now_fn = now_fn                # v0.23.9: the clock at Save (left open overnight)
        self.path = None
        # hooks the tests replace (the real ones open modal Windows dialogs)
        self.pick_folder_fn = lambda start: QFileDialog.getExistingDirectory(
            self, "Folder for the Excel report", start)
        self.confirm_fn = lambda path: QMessageBox.question(
            self, "Replace the file?",
            "“%s” is already in this folder.\n\nReplace it with the new report?"
            % os.path.basename(path)) == QMessageBox.StandardButton.Yes
        self.setObjectName("exportDlg")
        self.setWindowTitle("Questline - Report window")
        self.resize(460, 640)

        v = QVBoxLayout(self)
        v.setContentsMargins(20, 18, 20, 16)
        v.setSpacing(10)
        hello = QLabel("Open quests report")
        hello.setObjectName("focusHello")
        v.addWidget(hello)
        sub = QLabel("An Excel file for your supervisor. She can set her own priority, add "
                     "comments and new quests; your information stays locked.")
        sub.setObjectName("muted")
        sub.setWordWrap(True)
        v.addWidget(sub)
        if note:
            n = QLabel(note)
            n.setWordWrap(True)
            n.setStyleSheet("color:%s; font-weight:700;" % AMBER)
            v.addWidget(n)

        v.addWidget(self.heading("Your name (shown on the report)"))
        self.name = QLineEdit(settings.get("report_name"))
        self.name.setPlaceholderText("e.g. Your Name")
        self.name.setMaxLength(80)
        v.addWidget(self.name)

        row = QHBoxLayout()
        row.addWidget(self.heading("Chapters: the ones you share"), 1)
        self.btn_share = QPushButton("Share...")
        self.btn_share.setToolTip("Choose the chapters for this report and the team report")
        parts.label(self.btn_share, "report_share_btn")
        self.btn_share.clicked.connect(self.share_requested.emit)
        row.addWidget(self.btn_share)
        v.addLayout(row)
        self.chapters = QListWidget()
        self.chapters.setSelectionMode(QListWidget.SelectionMode.NoSelection)
        self.chapters.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        v.addWidget(self.chapters, 1)

        v.addWidget(self.heading("Save in this folder"))
        frow = QHBoxLayout()
        self.folder = remembered_folder(settings) or report.default_folder()
        self.folder_label = QLabel("")
        self.folder_label.setWordWrap(True)
        self.folder_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        frow.addWidget(self.folder_label, 1)
        b_folder = QPushButton("Change folder…")
        b_folder.clicked.connect(self.change_folder)
        frow.addWidget(b_folder)
        v.addLayout(frow)
        self.info = QLabel("")
        self.info.setWordWrap(True)
        self.info.setObjectName("muted")
        v.addWidget(self.info)

        done_row = QHBoxLayout()
        self.btn_open_file = QPushButton("Open the file")
        self.btn_open_file.clicked.connect(lambda: self.open_url(self.path))
        self.btn_open_folder = QPushButton("Open the folder")
        self.btn_open_folder.clicked.connect(lambda: self.open_url(os.path.dirname(self.path)))
        done_row.addWidget(self.btn_open_file)
        done_row.addWidget(self.btn_open_folder)
        done_row.addStretch(1)
        v.addLayout(done_row)

        foot = QHBoxLayout()
        foot.addStretch(1)
        b_close = QPushButton("Close")
        b_close.clicked.connect(self.close)
        self.btn_save = QPushButton("Save report")
        self.btn_save.setObjectName("primary")
        self.btn_save.setDefault(True)
        self.btn_save.clicked.connect(self.save)
        foot.addWidget(b_close)
        foot.addWidget(self.btn_save)
        v.addLayout(foot)
        self.show_done(False)
        self.show_chapters()

    @staticmethod
    def heading(text):
        lab = QLabel(text)
        lab.setStyleSheet("font-weight:700; margin-top:4px;")
        return lab

    # ---- chapters (v0.23.5: the Share... chapters, shown, not ticked here)
    def show_chapters(self):
        self.chapters.clear()
        for cid, name in shared_chapters(self.store, self.settings):
            done, total = self.store.progress(cid)
            it = QListWidgetItem("%s   (%d open)" % (name, total - done))
            it.setData(CID, cid)
            self.chapters.addItem(it)
        if not self.chapters.count():
            it = QListWidgetItem("Nothing shared yet: press Share... and tick chapters.")
            it.setFlags(Qt.ItemFlag.NoItemFlags)
            self.chapters.addItem(it)
        self.update_state()

    def skipped(self):
        return share_skip(self.store, self.settings)

    # ---- folder
    def change_folder(self):
        start = self.folder if os.path.isdir(self.folder) else report.default_folder()
        picked = self.pick_folder_fn(start)
        if picked:
            self.folder = os.path.normpath(picked)
            self.update_state()

    def update_state(self):
        self.folder_label.setText(self.folder)
        ok_folder = os.path.isdir(self.folder)
        any_chapter = bool(shared_chapters(self.store, self.settings))
        if not report.have_openpyxl():
            msg, ok = NEEDS_OPENPYXL, False
        elif not ok_folder:
            msg, ok = ("This folder isn't available right now (a USB stick or network drive "
                       "that isn't plugged in?). Choose another one."), False
        elif not any_chapter:
            msg, ok = "Press Share... and tick the chapters for the report.", False
        else:
            msg, ok = "The file will be called “%s”." % report.file_name(self.now.date()), True
        self.info.setText(msg)
        self.info.setStyleSheet("" if ok else "color:%s;" % DANGER)
        self.btn_save.setEnabled(ok)

    # ---- saving
    def save(self):
        if self.now_fn is not None:
            self.now = self.now_fn()
        path = os.path.join(self.folder, report.file_name(self.now.date()))
        if os.path.exists(path) and not self.confirm_fn(path):
            return None
        name = " ".join(self.name.text().split())
        try:
            report.export(self.store, self.folder, name, self.skipped(), self.now)
        except OSError as e:
            self.info.setText("Couldn't save the report (%s). If the file is open in Excel, "
                              "close it and try again." % (e.strerror or e))
            self.info.setStyleSheet("color:%s;" % DANGER)
            return None
        except Exception as e:              # v0.23.9: said plainly, never silently
            self.info.setText("Couldn't save the report (%s)." % e)
            self.info.setStyleSheet("color:%s;" % DANGER)
            return None
        self.settings.set("report_name", name)
        self.settings.set("report_folder", self.folder)
        self.settings.save()
        self.path = path
        self.info.setText("Saved: %s" % path)
        self.info.setStyleSheet("color:%s;" % OK_TEXT)
        self.show_done(True)
        self.exported.emit(path)
        return path

    def show_done(self, on):
        self.btn_open_file.setVisible(on)
        self.btn_open_folder.setVisible(on)

    @staticmethod
    def open_url(path):
        if path:
            QDesktopServices.openUrl(QUrl.fromLocalFile(path))
