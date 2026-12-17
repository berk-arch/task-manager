"""Small animations (v0.24): buttons, ticks, windows, bars, zoom and the status line.

One shared frame timer drives every running animation and stops as soon as nothing moves,
so nothing runs at rest. Each animation is short (0.1-0.5 s) and ends in exactly the state
it would have had without it. Calm mode (and the tests) switch them all off: `run` then
jumps straight to the end.

    motion.run(ms, step, done=None, key=None, owner=None)

`step(t)` gets 0..1 (eased); `key` replaces an animation already running under that key;
`owner` is a Qt object: when it is deleted, its animation is dropped quietly.
"""
import time

from PySide6.QtCore import Qt, QObject, QEvent, QTimer, QRectF
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import (QApplication, QWidget, QPushButton, QDialog, QMainWindow, QStatusBar,
                               QGraphicsOpacityEffect, QStyleOption, QStyle)

from .theme import shade

try:
    from shiboken6 import isValid as _alive
except ImportError:                     # pragma: no cover - comes with PySide6
    def _alive(_obj):
        return True

ENABLED = True          # tests switch this off (they want end states at once)
CALM = False            # Calm mode: the window sets this
clock = time.monotonic  # tests replace it
FRAME_MS = 16

_anims = []             # running: [start, seconds, step, done, key, owner, ease]
_timer = None


def on():
    return ENABLED and not CALM


def ease_out(t):
    return 1 - (1 - t) ** 3


def linear(t):
    return t


def _ease_in(t):
    return t * t                        # stays near the start a moment (the press-in)


def run(ms, step, done=None, key=None, owner=None, ease=ease_out):
    """Run a short animation; with animations off, jump to the end at once."""
    global _timer
    if key is not None:
        stop(key)
    if not on() or ms <= 0:
        step(1.0)
        if done:
            done()
        return
    _anims.append([clock(), ms / 1000.0, step, done, key, owner, ease])
    step(0.0)
    if _timer is None:
        _timer = QTimer()
        _timer.setInterval(FRAME_MS)
        _timer.timeout.connect(tick)
    if not _timer.isActive():
        _timer.start()


def stop(key, finish=False):
    """Stop the animation running under `key` (optionally jumping to its end first)."""
    for a in [a for a in _anims if a[4] == key]:
        _anims.remove(a)
        if finish:
            _call(a, 1.0, True)


def busy():
    return bool(_anims)


def finish_all():
    """Jump every running animation to its end (Calm mode switched on)."""
    for a in list(_anims):
        _anims.remove(a)
        _call(a, 1.0, True)


def _call(a, t, end):
    owner = a[5]
    if owner is not None and not _alive(owner):
        return
    try:
        a[2](a[6](t))
        if end and a[3]:
            a[3]()
    except RuntimeError:                # a Qt object went away mid-animation
        pass


def tick():
    """One frame for every running animation; the timer stops when none is left."""
    now = clock()
    for a in list(_anims):
        t = min(1.0, (now - a[0]) / a[1]) if a[1] > 0 else 1.0
        end = t >= 1.0
        if end:
            _anims.remove(a)
        _call(a, t, end)
    if not _anims and _timer is not None:
        _timer.stop()


def set_calm(calm):
    global CALM
    CALM = bool(calm)
    if CALM:
        finish_all()


# ---- buttons: hover fades in and out, a click presses in --------------------------------

HOVER_MS, PRESS_MS = 160, 220
HOVER_ALPHA = 22        # a faint light layer on top of the style sheet's hover colour
PRESS_ALPHA = 70        # a short dark "press-in"
SKIP_BUTTONS = {"linkBtn", "linkX", "doneHead"}     # text-like buttons: no layer


class Glow(QWidget):
    """A see-through layer on top of a button: light while hovered, dark for a moment when
    pressed. Hidden whenever it has nothing to show, so a button at rest looks as before."""

    def __init__(self, button):
        super().__init__(button)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
        self.setStyleSheet("background:transparent;")
        self.hover = 0.0        # 0..1
        self.press = 0.0        # 0..1
        self.setGeometry(button.rect())
        self.hide()

    def fit(self):
        self.setGeometry(self.parentWidget().rect())

    def set_levels(self, hover=None, press=None):
        if hover is not None:
            self.hover = hover
        if press is not None:
            self.press = press
        show = self.hover > 0.01 or self.press > 0.01
        if show != self.isVisible():
            self.setVisible(show)
            if show:
                self.raise_()
        if show:
            self.update()

    def paintEvent(self, _ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        rad = min(8.0, r.height() / 2)
        if self.hover > 0.01:
            p.setBrush(shade(int(HOVER_ALPHA * self.hover)))
            p.drawRoundedRect(r, rad, rad)
        if self.press > 0.01:
            p.setBrush(QColor(0, 0, 0, int(PRESS_ALPHA * self.press)))
            p.drawRoundedRect(r, rad, rad)
        p.end()


def glow_of(button, make=True):
    g = getattr(button, "_motion_glow", None)
    if g is not None and not _alive(g):
        g = None
    if g is None and make:
        g = Glow(button)
        button._motion_glow = g
    return g


def hover_button(button, inside):
    g = glow_of(button, make=inside)
    if g is None:
        return
    start, end = g.hover, (1.0 if inside else 0.0)
    run(HOVER_MS, lambda t: g.set_levels(hover=start + (end - start) * t),
        key=("hover", id(g)), owner=g)


def press_button(button):
    g = glow_of(button)
    g.fit()
    run(PRESS_MS, lambda t: g.set_levels(press=1.0 - t), key=("press", id(g)), owner=g, ease=_ease_in)


# ---- windows: fade in when they open -----------------------------------------------------

WINDOW_MS = 150
_WINDOW_TYPES = (Qt.WindowType.Dialog, Qt.WindowType.Window, Qt.WindowType.Tool)


def fades_in(w):
    """Pop-up windows fade in when they open; the main window, menus and tooltips don't."""
    return (w.isWindow() and not isinstance(w, QMainWindow)
            and (isinstance(w, QDialog) or w.windowType() in _WINDOW_TYPES)
            and not w.property("noFade"))


def fade_window(w):
    run(WINDOW_MS, lambda t: w.setWindowOpacity(0.0 + t), done=lambda: w.setWindowOpacity(1.0),
        key=("window", id(w)), owner=w)


def fade_widget(w, ms=160):
    """Fade a widget in (the quest panel). The effect is removed again at the end."""
    if not on():
        return
    eff = QGraphicsOpacityEffect(w)
    eff.setOpacity(0.0)
    w.setGraphicsEffect(eff)

    def step(t):
        if _alive(eff):
            eff.setOpacity(t)

    def done():
        if _alive(w) and w.graphicsEffect() is eff:
            w.setGraphicsEffect(None)
    run(ms, step, done=done, key=("fade", id(w)), owner=w)


# ---- the app-wide hook -------------------------------------------------------------------

class Hook(QObject):
    """Watches every widget event, but only acts on a few: button hover / press / resize,
    and a window being shown. Everything else is passed on at once."""
    BUTTON = {QEvent.Type.Enter, QEvent.Type.Leave, QEvent.Type.MouseButtonPress, QEvent.Type.Resize}

    def eventFilter(self, obj, ev):
        t = ev.type()
        if t in self.BUTTON:
            if isinstance(obj, QPushButton) and obj.objectName() not in SKIP_BUTTONS:
                if t == QEvent.Type.Resize:
                    g = glow_of(obj, make=False)
                    if g is not None:
                        g.fit()
                elif not on():
                    pass
                elif t == QEvent.Type.Enter:
                    if obj.isEnabled():
                        hover_button(obj, True)
                elif t == QEvent.Type.Leave:
                    hover_button(obj, False)
                elif obj.isEnabled() and ev.button() == Qt.MouseButton.LeftButton:
                    press_button(obj)
        elif t == QEvent.Type.Show and not ev.spontaneous():
            if isinstance(obj, QWidget) and on() and fades_in(obj):
                fade_window(obj)
        return False


_hook = None


def install():
    """Once per application: the buttons and windows get their animations from here, so the
    many button lines elsewhere don't change."""
    global _hook
    app = QApplication.instance()
    if app is None or (_hook is not None and _alive(_hook)):
        return
    _hook = Hook(app)
    app.installEventFilter(_hook)


# ---- the status line: a new message slides in --------------------------------------------

SLIDE_MS, SLIDE_PX = 220, 24


class SlideBar(QStatusBar):
    """The window's status line. A new message slides in from the left and fades in;
    when it has arrived the normal status bar drawing takes over again."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.slide = 1.0
        self.messageChanged.connect(self._new_message)

    def _new_message(self, text):
        if not text:
            return
        run(SLIDE_MS, self._set_slide, key=("slide", id(self)), owner=self)

    def _set_slide(self, t):
        self.slide = t
        self.update()

    def paintEvent(self, ev):
        msg = self.currentMessage()
        if self.slide >= 1.0 or not msg:
            return super().paintEvent(ev)
        p = QPainter(self)
        opt = QStyleOption()
        opt.initFrom(self)
        self.style().drawPrimitive(QStyle.PrimitiveElement.PE_Widget, opt, p, self)
        col = QColor(self.palette().color(self.foregroundRole()))
        col.setAlphaF(max(0.0, min(1.0, self.slide)))
        p.setPen(col)
        x = 6 - int(SLIDE_PX * (1.0 - self.slide))
        p.drawText(self.rect().adjusted(x, 0, -6, 0),
                   int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter | Qt.TextFlag.TextSingleLine),
                   msg)
        p.end()


# ---- numbers that glide: progress bars, map zoom -----------------------------------------

BAR_MS = 350


def glide_bar(bar, old, new):
    """A progress bar fills (or empties) smoothly from `old` to `new`."""
    if old is None or old == new:
        bar.setValue(new)
        return
    bar.setValue(old)
    run(BAR_MS, lambda t: bar.setValue(round(old + (new - old) * t)),
        key=("bar", id(bar)), owner=bar)
