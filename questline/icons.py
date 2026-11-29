"""Small icons drawn with QPainter, so no image files or emoji fonts are needed."""
from PySide6.QtCore import Qt, QRectF, QPointF, QSize
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QPushButton

from .theme import RED, BG, AMBER, TEAL


def draw_bell(p, r, color, width=1.4):
    """A small bell inside rect r (used on cards, buttons and in the tray)."""
    w, h = r.width(), r.height()
    x, y = r.left(), r.top()
    path = QPainterPath()
    path.moveTo(x + 0.18 * w, y + 0.72 * h)
    path.cubicTo(x + 0.28 * w, y + 0.6 * h, x + 0.22 * w, y + 0.18 * h, x + 0.5 * w, y + 0.16 * h)
    path.cubicTo(x + 0.78 * w, y + 0.18 * h, x + 0.72 * w, y + 0.6 * h, x + 0.82 * w, y + 0.72 * h)
    path.closeSubpath()
    p.save()
    p.setPen(QPen(QColor(color), width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap,
                  Qt.PenJoinStyle.RoundJoin))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawPath(path)
    p.drawLine(QPointF(x + 0.5 * w, y + 0.06 * h), QPointF(x + 0.5 * w, y + 0.16 * h))
    p.setBrush(QColor(color))
    p.drawEllipse(QPointF(x + 0.5 * w, y + 0.84 * h), 0.08 * w, 0.08 * h)
    p.restore()


def bell_icon(color=AMBER, size=18, dpr=2.0):
    pm = QPixmap(int(size * dpr), int(size * dpr))
    pm.setDevicePixelRatio(dpr)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    draw_bell(p, QRectF(1, 1, size - 2, size - 2), color, 1.6 * size / 18.0)
    p.end()
    return QIcon(pm)


def draw_link(p, r, color, width=1.4):
    """Two chain links side by side, inside rect r: "linked to a quest in another chapter"."""
    w, h = r.width(), r.height()
    x, y = r.left(), r.top()
    p.save()
    p.setPen(QPen(QColor(color), width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap,
                  Qt.PenJoinStyle.RoundJoin))
    p.setBrush(Qt.BrushStyle.NoBrush)
    lw, lh = 0.58 * w, 0.56 * h
    p.drawRoundedRect(QRectF(x, y + 0.22 * h, lw, lh), lh / 2, lh / 2)
    p.drawRoundedRect(QRectF(x + w - lw, y + 0.22 * h, lw, lh), lh / 2, lh / 2)
    p.restore()


def link_icon(color=TEAL, size=18, dpr=2.0):
    pm = QPixmap(int(size * dpr), int(size * dpr))
    pm.setDevicePixelRatio(dpr)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    draw_link(p, QRectF(1, 2, size - 2, size - 4), color, 1.6 * size / 18.0)
    p.end()
    return QIcon(pm)


def app_icon():
    """Questline's own icon (window and tray): an amber card with a dark tick."""
    icon = QIcon()
    for size in (16, 24, 32, 48, 64):
        pm = QPixmap(size, size)
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        s = size / 32.0
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(AMBER))
        p.drawRoundedRect(QRectF(2 * s, 2 * s, 28 * s, 28 * s), 7 * s, 7 * s)
        p.setPen(QPen(QColor(BG), 3.2 * s, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap,
                      Qt.PenJoinStyle.RoundJoin))
        path = QPainterPath()
        path.moveTo(9 * s, 16.5 * s)
        path.lineTo(14 * s, 21.5 * s)
        path.lineTo(23 * s, 10.5 * s)
        p.drawPath(path)
        p.end()
        icon.addPixmap(pm)
    return icon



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
