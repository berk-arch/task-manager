"""Size and speed check: how Questline copes with a lot of quests.

Builds throwaway data in a temp folder (your quests.json is never touched), then times
the things that happen on every change: saving, the undo snapshot, and redrawing the map
and mini window. Prints a table with OK / SLOW against the limits in LIMITS_MS.

Run:  python tools/size_check.py            (2000 quests, 200 per chapter)
      python tools/size_check.py 5000 300   (quests, quests per chapter)
Works in Spyder too (Run file). Needs nothing beyond PySide6."""
import os
import sys
import time
import shutil
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
if "QT_QPA_PLATFORM" not in os.environ and "--show" not in sys.argv:
    os.environ["QT_QPA_PLATFORM"] = "offscreen"     # no windows pop up
    if os.path.isdir(r"C:\Windows\Fonts"):
        os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")

from PySide6.QtWidgets import QApplication          # noqa: E402

# One change = save + snapshot + redraw. Above ~300 ms a click starts to feel sluggish.
LIMITS_MS = {"save": 150, "snapshot": 60, "redraw map": 250, "redraw 1 card": 120,
             "redraw mini": 100, "one change (all)": 300}
FILE_LIMIT_KB = 3000


def build(store, n, per_chapter):
    store.quests.clear()
    store.chapters = [c for c in store.chapters if c.get("special")]
    cid, prev = None, None
    for i in range(n):
        if i % per_chapter == 0:
            cid = store.add_chapter("Chapter %d" % (i // per_chapter + 1))
            prev = None
        k = i % per_chapter
        qid = store.add_quest(cid, "Quest %d: update the drawing and send it to review" % i,
                              (k % 20) * 190, (k // 20) * 100, [prev] if prev and k % 3 else [])
        q = store.quests[qid]
        q["desc"] = "Goal: something useful.\nDone when: it is checked and sent." * 2
        q["subtasks"] = [{"text": "Step %d" % j, "done": j == 0} for j in range(4)]
        q["done"] = i % 4 == 0
        prev = qid
    return cid


def timed(fn, repeat=3):
    best = None
    for _ in range(repeat):
        t = time.perf_counter()
        fn()
        ms = (time.perf_counter() - t) * 1000
        best = ms if best is None else min(best, ms)
    return best


def main(n=2000, per_chapter=200):
    app = QApplication.instance() or QApplication(sys.argv)
    from questline import window as W
    from questline.theme import QSS
    app.setStyleSheet(QSS)
    tmp = tempfile.mkdtemp()
    try:
        t = time.perf_counter()
        w = W.MainWindow(os.path.join(tmp, "quests.json"))
        start_ms = (time.perf_counter() - t) * 1000
        w.timer.stop()
        w.day_timer.stop()
        w.remind_timer.stop()
        w.store.daily["morning_asked"] = "9999-12-31"
        w.resize(1400, 850)
        w.show()
        w.cur = build(w.store, n, per_chapter)        # the last (full) chapter is shown
        w.store.save()
        w.refresh_all()
        app.processEvents()
        w.toggle_mini()
        app.processEvents()
        s = w.store
        qid = s.chapter_quests(w.cur)[0]["id"]
        flip = [0]

        def change_one():                   # a real edit: one card's title changes
            flip[0] += 1
            s.quests[qid]["title"] = "Quest %d" % flip[0]

        res = {
            "save": timed(s.save),
            "snapshot": timed(s.snapshot),
            "redraw map": timed(lambda: (w.rebuild_scene(), app.processEvents())),   # all cards
            "redraw 1 card": timed(lambda: (change_one(), w.refresh_scene(), app.processEvents())),
            "redraw mini": timed(lambda: (w.mini.refresh(), app.processEvents())),
        }
        res["one change (all)"] = timed(lambda: (change_one(), w.commit(), w.refresh_all(),
                                                 app.processEvents()))
        size_kb = os.path.getsize(s.path) / 1024
        from questline.config import UNDO_LIMIT, UNDO_MAX_MB, UNDO_MIN_STEPS
        snap_mb = len(s.snapshot()) / 1024 / 1024
        steps = min(UNDO_LIMIT, max(UNDO_MIN_STEPS, int(UNDO_MAX_MB / snap_mb) if snap_mb else UNDO_LIMIT))
        undo_mb = steps * snap_mb
        print("\nQuestline size check: %d quests, %d per chapter (temp data)\n" % (n, per_chapter))
        print("  %-18s %9s  %8s" % ("step", "time", "limit"))
        worst = "OK"
        for k, ms in res.items():
            ok = ms <= LIMITS_MS[k]
            worst = worst if ok else "SLOW"
            print("  %-18s %7.0f ms  %5d ms  %s" % (k, ms, LIMITS_MS[k], "OK" if ok else "SLOW"))
        print("  %-18s %7.0f ms" % ("start-up (empty)", start_ms))
        print("  %-18s %7.0f KB  %5d KB  %s" % ("quests.json", size_kb, FILE_LIMIT_KB,
                                              "OK" if size_kb <= FILE_LIMIT_KB else "BIG"))
        print("  %-18s %7.1f MB  (memory at most; keeps %d undo steps at this size)"
              % ("undo history", undo_mb, steps))
        print("\nResult: %s\n" % worst)
        w.mini.close_for_quit()
        w._quitting = True
        w.close()
        return res, size_kb
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    args = [int(a) for a in sys.argv[1:] if a.isdigit()]
    main(*args)
