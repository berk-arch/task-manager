"""The "Done when" / "Result" boxes in the quest panel (v0.24.3).

Folded away like "Waiting" and "Jira": a tick opens two boxes. Done when = what finishing the
quest needs (it travels with a quest you send, so the teammate knows what is asked); Result =
what came of it (sent back with "done"). On a quest a teammate sent you, Done when is theirs:
you can read it, not change it.
"""
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QWidget, QVBoxLayout, QLabel, QCheckBox, QPlainTextEdit

from .theme import AMBER

BOX_H = 58


class DoneWhenBox(QWidget):
    toggled = Signal(bool)              # the tick
    edited = Signal(str, str)           # field ("done_when" / "result"), its text

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("doneWhenBox")
        self.setStyleSheet("#doneWhenBox{background:transparent;}")
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(4)
        self.check = QCheckBox("Done when / Result")
        self.check.setToolTip("What finishing this quest needs, and what came of it.  "
                              "Sent with the quest; the Result comes back when it is done")
        self.check.clicked.connect(self.toggled.emit)
        v.addWidget(self.check)
        self.body = QWidget()
        self.body.setObjectName("doneWhenBody")
        self.body.setStyleSheet("#doneWhenBody{background:transparent;}")
        b = QVBoxLayout(self.body)
        b.setContentsMargins(0, 0, 0, 0)
        b.setSpacing(4)
        self.when_head = QLabel("DONE WHEN")
        self.when_head.setObjectName("h")
        self.when = QPlainTextEdit()
        self.when.setPlaceholderText("What must be true or delivered to finish this quest")
        self.result_head = QLabel("RESULT")
        self.result_head.setObjectName("h")
        self.result = QPlainTextEdit()
        self.result.setPlaceholderText("What came of it (numbers, file, answer...).  "
                                       "Sent back with Done")
        for box in (self.when, self.result):
            box.setFixedHeight(BOX_H)
            box.setTabChangesFocus(True)
        self.when.textChanged.connect(lambda: self._typed("done_when", self.when))
        self.result.textChanged.connect(lambda: self._typed("result", self.result))
        for w in (self.when_head, self.when, self.result_head, self.result):
            b.addWidget(w)
        v.addWidget(self.body)
        self._loading = False

    def _typed(self, field, box):
        if not self._loading:
            self.edited.emit(field, box.toPlainText())

    def show_quest(self, q, theirs, typing=lambda box: False):
        """Fill from quest q. theirs: a teammate sent it (Done when is read-only).
        typing(box): True while the user types in that box (it is then left alone)."""
        self._loading = True
        on = bool(q["done_when_on"])
        self.check.setChecked(on)
        self.check.setEnabled(not (theirs and q["done_when"].strip()))  # their request stays
        self.body.setVisible(on)
        if not typing(self.when) and self.when.toPlainText() != q["done_when"]:
            self.when.setPlainText(q["done_when"])
        if not typing(self.result) and self.result.toPlainText() != q["result"]:
            self.result.setPlainText(q["result"])
        self.when.setReadOnly(theirs)
        self.when_head.setText("DONE WHEN  ·  asked by %s" % q["from_name"] if theirs else "DONE WHEN")
        missing = bool(q["done_when"].strip()) and not q["result"].strip()
        self.result_head.setText("RESULT  ·  needed to finish" if missing and theirs else "RESULT")
        self.result_head.setStyleSheet("color:%s;" % AMBER if missing and theirs else "")
        self._loading = False

    def focus_result(self):
        self.body.setVisible(True)
        self.result.setFocus(Qt.FocusReason.OtherFocusReason)
