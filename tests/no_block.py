"""Tests must never wait for a person: a blocking dialog nobody answers would hang the run.

no_block.install() (every test file calls it) swaps Qt's blocking dialogs (QInputDialog,
QMessageBox, QFileDialog, QDialog.exec, QMenu.exec) for stand-ins that answer "cancel" at once
and note the call. Any test that opened one fails with the dialog's title, instead of
hanging. A test that wants an answer replaces the function itself (as several already do).
"""
import sys
import unittest

from PySide6.QtWidgets import QDialog, QFileDialog, QInputDialog, QMenu, QMessageBox

blocked = []


def _note(kind, args):
    text = next((a for a in args if isinstance(a, str)), "")
    blocked.append("%s(%r)" % (kind, text))


def _cancel(kind, value):
    def stand_in(*args, **kwargs):
        _note(kind, args)
        return value
    return staticmethod(stand_in)


def install():
    if getattr(QDialog, "_no_block", False):
        return
    QDialog._no_block = True
    for name, value in (("getText", ("", False)), ("getMultiLineText", ("", False)),
                        ("getItem", ("", False)), ("getInt", (0, False)),
                        ("getDouble", (0.0, False))):
        setattr(QInputDialog, name, _cancel("QInputDialog." + name, value))
    no = QMessageBox.StandardButton.No
    for name, value in (("question", no), ("warning", QMessageBox.StandardButton.Ok),
                        ("information", QMessageBox.StandardButton.Ok),
                        ("critical", QMessageBox.StandardButton.Ok)):
        setattr(QMessageBox, name, _cancel("QMessageBox." + name, value))
    for name, value in (("getExistingDirectory", ""), ("getOpenFileName", ("", "")),
                        ("getSaveFileName", ("", ""))):
        setattr(QFileDialog, name, _cancel("QFileDialog." + name, value))

    def dialog_exec(self, *args):
        _note(type(self).__name__ + ".exec", (self.windowTitle(),))
        return 0
    QDialog.exec = dialog_exec

    def menu_exec(self, *args):
        _note("QMenu.exec", (self.title(),))
        return None
    QMenu.exec = menu_exec

    real_run = unittest.TestCase.run

    def run(self, result=None):
        del blocked[:]
        out = real_run(self, result)
        if blocked and result is not None:
            try:
                raise AssertionError("opened a blocking dialog nobody can answer: "
                                     + ", ".join(blocked))
            except AssertionError:
                result.addFailure(self, sys.exc_info())
            del blocked[:]
        return out
    unittest.TestCase.run = run



