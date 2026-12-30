"""Run: python -m unittest discover -s pipeline/israel/tests"""
import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "pipeline"))

from israel import extension_orders as orders  # noqa: E402
from israel.pdf_text import logical  # noqa: E402

PAGES = sorted(p for p in orders.PAGES_DIR.glob("*.md") if p.stem not in {"index", "page"} and "\nmissing_text: true\n" not in p.read_text(encoding="utf-8")[:3000])
TEXTS = {p.stem: p.read_text(encoding="utf-8") for p in PAGES}


class ReadingOrder(unittest.TestCase):
    def test_numbers_and_latin_keep_their_direction(self):
        self.assertEqual(logical("1957-ז\"ישתה"), "התשי\"ז-1957")
        self.assertEqual(logical("6X112( תועש 672"), "672 שעות (6X112")
        self.assertEqual(logical(".6.3.2024 םוימ"), "מיום 6.3.2024.")


class Listing(unittest.TestCase):
    def entry(self, title, subject="pension"):
        return {"UrlName": "a", "Data": {"title": title, "subject": subject, "file_att": [{"FileName": "א.pdf"}]}}

    def test_cancelled_orders_are_marked_and_the_word_leaves_the_title(self):
        found = orders.describe(self.entry("צו הרחבה בדבר נסיעות (החל מתאריך 1.1.12 (מבוטל)"))
        self.assertEqual(found["title"], "צו הרחבה בדבר נסיעות (החל מתאריך 1.1.12)")
        self.assertTrue(found["repealed"])
        self.assertEqual(found["year"], 2012)

    def test_year_and_subject(self):
        found = orders.describe(self.entry("צו הרחבה לביטוח פנסיוני מקיף במשק 2007"))
        self.assertEqual((found["year"], found["subjects"], found["repealed"]), (2007, ["פנסיה"], False))


class Pages(unittest.TestCase):
    def test_every_listed_order_has_text_or_a_link(self):
        others = json.loads((orders.PAGES_DIR / "without-text.json").read_text(encoding="utf-8"))
        self.assertGreater(len(TEXTS), 40)
        self.assertFalse(TEXTS.keys() & {o["id"] for o in others})
        self.assertTrue(all(o["url"].startswith("https://www.gov.il/") for o in others))

    def test_pages_hold_an_order_and_nothing_misread(self):
        for name, text in TEXTS.items():
            with self.subTest(name):
                if not re.search(r'^title: ".*(?:תיקון|עדכון)', text, re.M):  # a correction and a notice of new sums are short
                    self.assertRegex(text, "הסכמים קיבוציים|הסכם קיבוצי|ההסכם")
                    self.assertRegex(text, r"מצווה|מורחב")
                self.assertNotRegex(text, "[\ue000-\uf8ff]|\\(cid:")
                self.assertNotRegex(text, r"(?<!ב)ילקוט הפרסומים \d+,")  # the foot of a page
                self.assertNotRegex(text, r"[א-ת]\d{3,}[א-ת]")

    def test_known_order(self):
        text = TEXTS["extention-order-short-week-2018"]
        self.assertIn("ששבוע העבודה יעמוד על 42 שעות עבודה, ללא הפחתה בשכר", text)
        self.assertIn("שכר השעה יחושב על בסיס של 182 שעות לחודש עבודה", text)
        self.assertEqual(re.findall(r"^- \*\*2\.\*\* .*", text, re.M), ["- **2.** קיצור שבוע עבודה במשק"])


if __name__ == "__main__":
    unittest.main()
