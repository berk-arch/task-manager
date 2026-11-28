"""Card placement helpers for the map: Alt-snap to neighbours, and the align commands.
Pure Python (no Qt), positions are card top-left corners in scene units."""
import re

from .config import NODE_W, NODE_H, GRID

SNAP_DIST = 30          # Alt-snap reaches this far (scene units) on each axis
GAP = 20                # minimum free space between aligned cards


def snap_to_neighbours(x, y, others, dist=SNAP_DIST):
    """Line (x, y) up with the closest other card's column and/or row.
    others: [(x, y), ...]. Returns (x, y, col_card, row_card); the cards are the (x, y)
    of the neighbour each axis snapped to, or None when nothing was close enough."""
    col = row = None
    best_dx = best_dy = dist + 1
    for ox, oy in others:
        dx, dy = abs(ox - x), abs(oy - y)
        if dx <= dist and (dx < best_dx or (dx == best_dx and col and abs(oy - y) < abs(col[1] - y))):
            col, best_dx = (ox, oy), dx
        if dy <= dist and (dy < best_dy or (dy == best_dy and row and abs(ox - x) < abs(row[0] - x))):
            row, best_dy = (ox, oy), dy
    return (col[0] if col else x), (row[1] if row else y), col, row


def _up_to_grid(v):
    return -(-v // GRID) * GRID


def align_row(cards):
    """cards: {id: (x, y)}. All get the y of the left-most card, keep their left-to-right
    order, and are pushed apart where they would overlap. Returns {id: (x, y)}."""
    order = sorted(cards, key=lambda k: (cards[k][0], cards[k][1]))
    y0 = cards[order[0]][1]
    out, last = {}, None
    for k in order:
        x = cards[k][0]
        if last is not None:
            x = max(x, _up_to_grid(last + NODE_W + GAP))
        out[k] = (x, y0)
        last = x
    return out


def align_column(cards):
    """Like align_row, but one above the other with the x of the top-most card."""
    order = sorted(cards, key=lambda k: (cards[k][1], cards[k][0]))
    x0 = cards[order[0]][0]
    out, last = {}, None
    for k in order:
        y = cards[k][1]
        if last is not None:
            y = max(y, _up_to_grid(last + NODE_H + GAP))
        out[k] = (x0, y)
        last = y
    return out


def space_evenly(cards):
    """Equal gaps between the cards along the direction they are spread in (wider than tall:
    left to right, else top to bottom). The first card stays put; the gap never gets
    smaller than needed to keep the cards apart."""
    if len(cards) < 3:
        return dict(cards)
    xs = [p[0] for p in cards.values()]
    ys = [p[1] for p in cards.values()]
    horizontal = (max(xs) - min(xs)) >= (max(ys) - min(ys))
    axis = 0 if horizontal else 1
    order = sorted(cards, key=lambda k: (cards[k][axis], cards[k][1 - axis]))
    first, end = cards[order[0]][axis], cards[order[-1]][axis]
    step = max((end - first) / (len(order) - 1), (NODE_W if horizontal else NODE_H) + GAP)
    out = {}
    for i, k in enumerate(order):
        x, y = cards[k]
        v = int(round(first + i * step))
        out[k] = (v, y) if horizontal else (x, v)
    return out


# "- x", "* x", "• x", "1. x", "2) x", "[ ] x", "[x] x"; never "-5 V" or "3.5 mm"
_BULLET = re.compile(r"^\s*(?:[-*•·>]+(?=\s)|\[\s?[xX]?\s?\]|\d{1,3}[.)](?=\s))\s*")


def text_to_titles(text, limit=200):
    """Lines of pasted text -> quest titles: bullets / numbering / [ ] removed, blanks skipped,
    each title at most `limit` characters."""
    out = []
    for line in text.splitlines():
        t = _BULLET.sub("", line, count=1).strip()
        if t:
            out.append(t[:limit])
    return out
