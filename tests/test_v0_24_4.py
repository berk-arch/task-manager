"""v0.24.4: quests.json is saved compact, on one long line; old indented files still load."""
import json
import os
import unittest

from base import tmp_dir

from questline.store import Store


class CompactSave(unittest.TestCase):
    def setUp(self):
        self.path = os.path.join(tmp_dir(self), "quests.json")
        self.st = Store(self.path)
        cid = self.st.chapters[0]["id"]
        self.st.add_quest(cid, "Çizim kontrolü, rev C", 10, 20)
        self.st.save()

    def text(self):
        with open(self.path, encoding="utf-8") as f:
            return f.read()

    def test_one_line_and_smaller_than_indented(self):
        text = self.text()
        self.assertEqual(text.count("\n"), 0)
        self.assertIn("Çizim kontrolü, rev C", text)        # readable letters, not \u escapes
        self.assertLess(len(text), len(json.dumps(self.st.to_dict(), indent=2, ensure_ascii=False)))

    def test_compact_file_loads_back_the_same(self):
        self.assertEqual(Store(self.path).to_dict(), self.st.to_dict())

    def test_old_indented_file_loads_the_same(self):
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump(self.st.to_dict(), f, indent=2, ensure_ascii=False)
        self.assertEqual(Store(self.path).to_dict(), self.st.to_dict())


if __name__ == "__main__":
    unittest.main()
