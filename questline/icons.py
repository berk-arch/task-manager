"""Small icons drawn with QPainter, so no image files or emoji fonts are needed."""
from PySide6.QtCore import Qt, QRectF, QPointF, QSize
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QPushButton

from .theme import RED, BG


def trash_pixmap(color, size=18, dpr=2.0):
    pm = QPixmap(int(size * dpr), int(size * dpr))
    pm.setDevicePixelRatio(dpr)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    s = size / 18.0
    pen = QPen(QColor(color), 1.6 * s, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap,
               Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawLine(QPointF(3 * s, 4.5 * s), QPointF(15 * s, 4.5 * s))          # lid
    p.drawRoundedRect(QRectF(7 * s, 2 * s, 4 * s, 2.5 * s), 0.8 * s, 0.8 * s)   # handle
    p.drawRoundedRect(QRectF(4.5 * s, 4.5 * s, 9 * s, 11.5 * s), 1.5 * s, 1.5 * s)  # bin
    for x in (7.5, 9, 10.5):                                                 # ribs
        p.drawLine(QPointF(x * s, 7.5 * s), QPointF(x * s, 13 * s))
    p.end()
    return pm


class TrashButton(QPushButton):
    """Square red delete button with only a trash-can icon. Filled red on hover."""

    def __init__(self, tooltip="Delete", parent=None):
        super().__init__(parent)
        self.setObjectName("trash")
        self.setToolTip(tooltip)
        self.setAccessibleName(tooltip)
        self._icons = (QIcon(trash_pixmap(RED)), QIcon(trash_pixmap(BG)))
        self.setIcon(self._icons[0])
        self.setIconSize(QSize(18, 18))

    def enterEvent(self, ev):
        if self.isEnabled():
            self.setIcon(self._icons[1])
        super().enterEvent(ev)

    def leaveEvent(self, ev):
        self.setIcon(self._icons[0])
        super().leaveEvent(ev)
