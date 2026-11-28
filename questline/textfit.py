"""Fit text into a small box: word wrap, break over-long words, shrink the font, ellipsis last.

Used for quest titles on map cards and mini-window rows. Only QtGui (fonts and metrics),
no widgets, so it is easy to test.
"""
from PySide6.QtCore import Qt
from PySide6.QtGui import QFont, QFontMetricsF

ELLIPSIS = "…"


def _width(fm, s):
    return fm.horizontalAdvance(s)


def _split_long_word(fm, word, width):
    """Cut a word that is wider than the box into pieces that fit (at least 1 char each)."""
    pieces = []
    while word and _width(fm, word) > width:
        n = 1
        while n < len(word) and _width(fm, word[:n + 1]) <= width:
            n += 1
        # prefer breaking after a separator like - / _ . if there is one near the end
        cut = n
        for i in range(n, max(0, n - 8), -1):
            if word[i - 1] in "-/_.":
                cut = i
                break
        pieces.append(word[:cut])
        word = word[cut:]
    if word:
        pieces.append(word)
    return pieces


def wrap(text, fm, width, max_lines):
    """Wrap text into at most max_lines lines no wider than width.

    Returns (lines, complete): complete is False when the text had to be cut,
    in which case the last line ends with an ellipsis."""
    words = text.split()
    lines, cur = [], ""
    for i, word in enumerate(words):
        cand = (cur + " " + word) if cur else word
        if _width(fm, cand) <= width:
            cur = cand
            continue
        if cur:
            lines.append(cur)
            cur = ""
        pieces = _split_long_word(fm, word, width)
        lines.extend(pieces[:-1])
        cur = pieces[-1] if pieces else ""
    if cur:
        lines.append(cur)
    if len(lines) <= max_lines:
        return lines, True
    head = lines[:max_lines - 1]
    rest = " ".join(lines[max_lines - 1:])
    last = fm.elidedText(rest, Qt.TextElideMode.ElideRight, width)
    if not last.endswith(ELLIPSIS):        # elidedText can return the text unchanged when it barely fits
        last = fm.elidedText(rest + " " + ELLIPSIS * 3, Qt.TextElideMode.ElideRight, width)
    return head + [last], False


def fit(text, family, sizes, width, height, bold=True):
    """Largest font size (from `sizes`, biggest first) at which `text` fits completely into
    width x height. Falls back to the smallest size with an ellipsis.

    Returns (font, lines, line_height, complete)."""
    best = None
    for size in sizes:
        f = QFont(family)
        f.setPointSizeF(size)
        f.setBold(bold)
        fm = QFontMetricsF(f)
        lh = fm.lineSpacing()
        max_lines = max(1, int(height // lh))
        lines, complete = wrap(text, fm, width, max_lines)
        best = (f, lines, lh, complete)
        if complete:
            return best
    return best
