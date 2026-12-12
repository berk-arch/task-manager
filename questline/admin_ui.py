"""The admin password windows (v0.23.5): set it up, change it, and Team report... (v0.23.6:
the password, then one Excel file for the whole team).

Not modal. The password is only held while the background helper uses it; it is never saved
(see teamlock.py). The wiring is in window_admin.py."""
import os

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton,
                               QFileDialog, QMessageBox)

from . import parts
from .teamlock import MIN_PASSWORD
from .theme import MUTED, RED, TEAL

TEXT = {
    "setup": ("Set the admin password",
              "Only the admin makes the team report. Everyone's shared chapters are locked so "
              "that only this password opens them. Choose one only you know (at least %d "
              "characters). It is never saved, and it can't be shown again if you forget it."
              % MIN_PASSWORD,
              ["Password", "Password again"], "Set password"),
    "report": ("Team report",
               "Type the admin password. Questline opens everyone's shared file and saves one "
               "Excel file for your supervisor: the open quests each person shares and the "
               "quests sent between colleagues.",
               ["Password"], "Make report"),
    "change": ("Change the admin password",
               "The shared files stay readable: only the password that opens them changes.",
               ["Old password", "New password", "New password again"], "Change"),
}


WIDTH = 460


class AdminWindow(QDialog):
    def __init__(self, mode, parent=None):
        super().__init__(parent)
        self.mode = mode
        title, why, labels, ok = TEXT[mode]
        self.setObjectName("adminWindow")
        self.setWindowTitle(title)
        self.setModal(False)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        v = QVBoxLayout(self)
        v.setContentsMargins(18, 16, 18, 14)
        v.setSpacing(8)
        hello = QLabel(title)
        hello.setObjectName("focusHello")
        v.addWidget(hello)
        text = QLabel(why)
        text.setObjectName("muted")
        text.setWordWrap(True)
        v.addWidget(text)
        self.fields = []
        for label in labels:
            v.addWidget(QLabel(label))
            box = QLineEdit()
            box.setEchoMode(QLineEdit.EchoMode.Password)
            box.setMaxLength(200)
            parts.label(box, "admin_password_box")
            box.returnPressed.connect(lambda: self.btn_ok.click())
            v.addWidget(box)
            self.fields.append(box)
        self.path = None
        if mode == "report":                # v0.23.6: where the file goes, and opening it
            # hooks the tests replace (the real ones open modal Windows dialogs)
            self.pick_folder_fn = lambda start: QFileDialog.getExistingDirectory(
                self, "Folder for the team report", start)
            self.confirm_fn = lambda path: QMessageBox.question(
                self, "Replace the file?",
                "“%s” is already in this folder.\n\nReplace it with the new team report?"
                % os.path.basename(path)) == QMessageBox.StandardButton.Yes
            f = QHBoxLayout()
            self.folder_label = QLabel("")
            self.folder_label.setObjectName("muted")
            self.folder_label.setWordWrap(True)
            self.folder_label.setTextInteractionFlags(
                Qt.TextInteractionFlag.TextSelectableByMouse)
            f.addWidget(self.folder_label, 1)
            self.btn_folder = QPushButton("Change folder…")
            f.addWidget(self.btn_folder)
            v.addLayout(f)
        self.info = QLabel("")
        self.info.setWordWrap(True)
        self.info.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        v.addWidget(self.info)
        b = QHBoxLayout()
        if mode == "report":
            self.btn_open_file = QPushButton("Open the file")
            self.btn_open_file.clicked.connect(lambda: self.open_url(self.path))
            self.btn_open_folder = QPushButton("Open the folder")
            self.btn_open_folder.clicked.connect(
                lambda: self.open_url(os.path.dirname(self.path or "")))
            b.addWidget(self.btn_open_file)
            b.addWidget(self.btn_open_folder)
            self.show_done(False)
        b.addStretch(1)
        self.btn_close = QPushButton("Close")
        self.btn_close.clicked.connect(self.close)
        self.btn_ok = QPushButton(ok)
        self.btn_ok.setObjectName("primary")
        self.btn_ok.setDefault(True)
        parts.label(self.btn_ok, "admin_ok_btn")
        b.addWidget(self.btn_close)
        b.addWidget(self.btn_ok)
        v.addLayout(b)
        self.fit()

    def fit(self):
        """Tall enough for every wrapped line (Qt guesses wrapped text too short)."""
        h = self.layout().heightForWidth(WIDTH)
        self.setMinimumHeight(h)
        self.resize(WIDTH, h)

    def showEvent(self, event):
        super().showEvent(event)
        self.fit()                  # again once shown: the style has set the real font sizes

    def set_folder(self, folder, name):
        """Report mode: the folder (shared with Ctrl+E) and the file name."""
        self.folder = folder
        self.folder_label.setText("Saved in %s as “%s”" % (folder, name))
        self.fit()

    def show_done(self, on):
        self.btn_open_file.setVisible(on)
        self.btn_open_folder.setVisible(on)

    @staticmethod
    def open_url(path):
        if path:
            QDesktopServices.openUrl(QUrl.fromLocalFile(path))

    def values(self):
        return [f.text() for f in self.fields]

    def problem(self):
        """What's wrong with what was typed ("" when it can be sent)."""
        vals = self.values()
        if not all(vals):
            return "Type the password%s." % ("" if len(vals) == 1 else "s")
        if self.mode in ("setup", "change"):
            new, again = vals[-2], vals[-1]
            if len(new) < MIN_PASSWORD:
                return "The password needs at least %d characters." % MIN_PASSWORD
            if new != again:
                return "The two passwords are not the same."
        return ""

    def say(self, text, colour=MUTED):
        self.info.setText(text)
        self.info.setStyleSheet("color:%s;" % colour)
        self.fit()                          # the answer can take several lines

    def busy(self, text):
        self.say(text)
        self.btn_ok.setEnabled(False)

    def error(self, text, clear=False):
        self.say(text, RED)
        self.btn_ok.setEnabled(True)
        if clear:
            for f in self.fields:
                f.clear()
            self.fields[0].setFocus()

    def finished_ok(self, text):
        """Done: the message stays, the boxes are emptied and Close is all that is left."""
        self.say(text, TEAL)
        for f in self.fields:
            f.clear()
            f.setEnabled(False)
        self.btn_ok.hide()
        self.btn_close.setDefault(True)


WORDS = {"nothing": "shares nothing", "old version": "older Questline (%s): update it",
         "not yet": "not written with the current padlock yet (needs their Questline running)",
         "damaged": "file damaged; it is written again within 10 minutes"}


def check_text(rows, saved=""):
    """The answer in plain words. rows: (person, state, detail); saved: the file's name."""
    ready = ["%s (%d chapter%s)" % (n, d, "" if d == 1 else "s")
             for n, st, d in rows if st == "ready"]
    if saved:
        lines = ["Saved: %s" % saved,
                 "Shared chapters in it: " + (", ".join(ready) if ready else "nobody's yet")
                 + "."]
    else:
        lines = ["Password OK.",
                 "Ready for the team report: " + (", ".join(ready) if ready else "nobody yet")
                 + "."]
    for name, st, detail in rows:
        if st != "ready":
            w = WORDS.get(st, st)
            lines.append("%s: %s." % (name, w % detail if "%s" in w else w))
    return "\n".join(lines)
