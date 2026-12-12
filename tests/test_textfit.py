"""Long titles: wrapping, font shrinking and ellipsis, measured with the real Segoe UI font.

Offscreen Qt has no fonts of its own, so the Windows font folder is handed to it.
On a machine without Segoe UI the size-sensitive tests are skipped."""
import os
import sys
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if os.path.isdir(r"C:\Windows\Fonts"):
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from PySide6.QtGui import QFont, QFontInfo, QFontMetricsF    # noqa: E402
from PySide6.QtWidgets import QApplication                    # noqa: E402

app = QApplication.instance() or QApplication(sys.argv)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import no_block                                                   # noqa: E402
no_block.install()                      # tests never wait for a dialog nobody answers

from questline.textfit import wrap, fit, ELLIPSIS             # noqa: E402
from questline.map_items import fit_card_title, TITLE_BOX, TITLE_SIZES   # noqa: E402
from questline.templates import TEMPLATES                     # noqa: E402

HAS_SEGOE = QFontInfo(QFont("Segoe UI")).family() == "Segoe UI"

# Realistic titles up to 60 characters: these must be shown completely on a card.
LONG_TITLES = [
    "Run strength & tolerance analysis",
    "Check drawings against company standard",
    "Prepare FMEA for hinge bracket assembly rev C",
    "Update BOM after supplier change for bracket",
    "Review supplier quote for aluminium extrusion",
    "Send drawing package BRK-2024-00017-REV-B to QA",
    "Toplantı notlarını hazırla ve ekibe gönder (Çarşamba)",
    "Coordinate test plan with lab, quality and production team",
]


def font(size=9.5, bold=True):
    f = QFont("Segoe UI")
    f.setPointSizeF(size)
    f.setBold(bold)
    return QFontMetricsF(f)


class TestWrap(unittest.TestCase):
    def test_short_text_one_line(self):
        lines, ok = wrap("Short", font(), 128, 3)
        self.assertEqual((lines, ok), (["Short"], True))

    def test_words_kept_together_and_lines_fit(self):
        fm = font()
        lines, ok = wrap("Run strength and tolerance analysis now", fm, 128, 3)
        self.assertTrue(ok)
        self.assertEqual(" ".join(lines), "Run strength and tolerance analysis now")
        for line in lines:
            self.assertLessEqual(fm.horizontalAdvance(line), 128)

    def test_long_word_is_broken_not_cut(self):
        fm = font()
        word = "BRK-2024-00017-REV-B-ASSEMBLY-DRAWING"
        lines, ok = wrap(word, fm, 100, 4)
        self.assertTrue(ok)
        self.assertEqual("".join(lines), word)                  # nothing lost
        self.assertGreater(len(lines), 1)
        for line in lines:
            self.assertLessEqual(fm.horizontalAdvance(line), 100)
        self.assertTrue(lines[0].endswith("-"))                 # breaks after a separator

    def test_too_long_ends_with_ellipsis(self):
        fm = font()
        lines, ok = wrap("word " * 40, fm, 128, 2)
        self.assertFalse(ok)
        self.assertEqual(len(lines), 2)
        self.assertTrue(lines[-1].endswith(ELLIPSIS))
        self.assertLessEqual(fm.horizontalAdvance(lines[-1]), 128)

    def test_fit_prefers_biggest_font(self):
        f, lines, lh, ok = fit("Short title", "Segoe UI", (9.5, 7.5), 128, 41)
        self.assertTrue(ok)
        self.assertEqual(f.pointSizeF(), 9.5)


@unittest.skipUnless(HAS_SEGOE, "Segoe UI not available")
class TestCardTitles(unittest.TestCase):
    def check_fits(self, title):
        f, lines, lh, ok = fit_card_title(title)
        fm = QFontMetricsF(f)
        self.assertLessEqual(len(lines) * lh, TITLE_BOX.height() + 0.5, title)
        for line in lines:
            self.assertLessEqual(fm.horizontalAdvance(line), TITLE_BOX.width() + 0.5, title)
        return f, lines, ok

    def test_realistic_long_titles_fit_completely(self):
        for t in LONG_TITLES:
            with self.subTest(title=t):
                self.assertLessEqual(len(t), 60)
                f, lines, ok = self.check_fits(t)
                self.assertTrue(ok, "%r was cut: %r" % (t, lines))
                self.assertEqual(" ".join(lines).replace("- ", "-"), t.replace("- ", "-")
                                 if " " in t else t)

    def test_all_template_titles_fit(self):
        for tpl in TEMPLATES:
            for q in tpl["quests"]:
                with self.subTest(title=q["title"]):
                    self.assertTrue(self.check_fits(q["title"])[2])

    def test_short_titles_keep_the_big_font(self):
        f, lines, ok = self.check_fits("Hold design review")
        self.assertEqual(f.pointSizeF(), TITLE_SIZES[0])

    def test_very_long_title_is_shortened_safely(self):
        t = ("Prepare the complete documentation package for the customer audit including "
             "all test reports, drawings and certificates")
        f, lines, ok = self.check_fits(t)
        self.assertFalse(ok)
        self.assertEqual(len(lines), 3)
        self.assertTrue(lines[-1].endswith(ELLIPSIS))


@unittest.skipUnless(HAS_SEGOE, "Segoe UI not available")
class TestMiniTitles(unittest.TestCase):
    def test_long_title_uses_two_lines_in_mini_row(self):
        import shutil
        import tempfile
        from questline.theme import QSS
        from questline.window import MainWindow
        from questline.mini import MiniRow
        app.setStyleSheet(QSS)
        d = tempfile.mkdtemp()
        try:
            w = MainWindow(os.path.join(d, "quests.json"))
            w.show()
            s = w.store
            s.quests.clear()
            short = s.add_to_inbox("Call lab")
            long_ = s.add_to_inbox("Coordinate test plan with lab, quality and production team")
            w.schedule_refresh()
            w.toggle_mini()
            for _ in range(4):
                app.processEvents()
            w.mini.resize(300, 420)
            for _ in range(4):
                app.processEvents()
            rows = {r.qid: r for r in w.mini.rows if isinstance(r, MiniRow)}
            lt, st = rows[long_].title, rows[short].title
            self.assertEqual(len(lt.lines_for(lt.width())[0]), 2)
            self.assertEqual(len(st.lines_for(st.width())[0]), 1)
            self.assertGreater(lt.height(), st.height())          # the row really grew
            self.assertLessEqual(w.mini.list_host.width(), w.mini.area.viewport().width())
            w.close()
        finally:
            shutil.rmtree(d, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
