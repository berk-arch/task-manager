"""v0.26: a light theme next to the dark one, picked in the menus, used from the next start."""
import json
import os
import subprocess
import sys
import unittest

from base import tmp_dir

from questline import theme, themepick
from questline.settings import Settings

from test_editing import WindowCase

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def contrast(a, b):
    """WCAG contrast ratio of two '#rrggbb' colours (1 = none, 21 = black on white)."""
    def lum(c):
        ch = [int(c[i:i + 2], 16) / 255 for i in (1, 3, 5)]
        ch = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in ch]
        return 0.2126 * ch[0] + 0.7152 * ch[1] + 0.0722 * ch[2]
    hi, lo = sorted((lum(a), lum(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


class Choice(unittest.TestCase):
    def test_read_from_settings_next_to_the_data(self):
        d = tmp_dir(self)
        data = os.path.join(d, "quests.json")
        self.assertEqual(themepick.read(data), "dark")                  # no settings yet
        for saved, want in (({"theme": "light"}, "light"), ({"theme": "pink"}, "dark"), ([], "dark")):
            with open(os.path.join(d, "settings.json"), "w", encoding="utf-8") as f:
                json.dump(saved, f)
            self.assertEqual(themepick.read(data), want)
        s = Settings(os.path.join(d, "settings.json"))
        self.assertEqual(s.get("theme"), "dark")                        # a bad value is cleaned

    def test_light_is_used_when_picked_before_start(self):
        code = ("from questline import themepick; themepick.MODE = 'light'\n"
                "from questline import theme; print(theme.MODE, theme.BG, theme.QSS.count(theme.BG) > 0)")
        out = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True,
                             env=dict(os.environ, QT_QPA_PLATFORM="offscreen"), timeout=60)
        self.assertEqual(out.stdout.split(), ["light", theme.LIGHT["BG"], "True"], out.stderr)

    def test_light_colours_are_readable(self):
        L = theme.LIGHT
        self.assertEqual(set(L), set(theme.DARK))
        for fg, bg, need in (("TEXT", "BG", 7), ("TEXT", "PANEL", 7), ("MUTED", "PANEL", 4.5),
                             ("MUTED", "CARD", 4.5), ("ON_AMBER", "AMBER", 3), ("TEAL", "PANEL", 3),
                             ("RED", "PANEL", 3), ("BLUE", "CARD", 3), ("OVERDUE_TEXT", "OVERDUE_FILL", 4.5),
                             ("TODAY_TEXT", "TODAY_FILL", 4.5), ("SOON", "SOON_FILL", 4.5),
                             ("TASK_DONE_TEXT", "TASK_DONE_FILL", 4.5), ("DANGER", "PANEL", 4.5)):
            self.assertGreaterEqual(contrast(L[fg], L[bg]), need, (fg, bg))


class Menu(WindowCase):
    def test_switch_saves_and_waits_for_a_restart(self):
        other = "light" if theme.MODE == "dark" else "dark"
        msg = self.w.set_theme(other)
        self.assertEqual(self.w.settings.get("theme"), other)
        self.assertIn("next time", msg)
        with open(self.w.settings.path, encoding="utf-8") as f:
            self.assertEqual(json.load(f)["theme"], other)
        self.assertNotIn("next time", self.w.set_theme(theme.MODE))    # back to the one in use

    def test_submenu_ticks_the_saved_choice(self):
        from PySide6.QtWidgets import QMenu
        self.w.settings.set("theme", "light")
        m = QMenu()
        sub = self.w.theme_menu(m, lambda text, fn, parent: parent.addAction(text, fn))
        self.assertEqual([a.text() for a in sub.actions() if a.isChecked()], ["Light"])
        self.w.settings.set("theme", "dark")
        sub.aboutToShow.emit()                                          # the tray menu, later
        self.assertEqual([a.text() for a in sub.actions() if a.isChecked()], ["Dark"])


if __name__ == "__main__":
    unittest.main()
