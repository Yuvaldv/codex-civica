"""python israel/tests/test_missing.py"""
import json
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from israel import missing  # noqa: E402

FILES = (missing.treaties.PAGES_DIR, missing.extension_orders.PAGES_DIR)
FOLDERS = (*FILES, missing.laws.PAGES_DIR, missing.regulations.PAGES_DIR, missing.municipal.PAGES_DIR)
PAGES = [p for folder in FOLDERS for p in folder.glob("*.md") if missing.is_missing(p)]


class Missing(unittest.TestCase):
    def test_every_page_says_what_is_missing_and_where_to_go(self):
        self.assertGreater(len(PAGES), 0)
        for page in PAGES:
            text = page.read_text(encoding="utf-8")
            with self.subTest(page.name):
                for heading in ("מה חסר", "למה הוא חסר", "מה אפשר לעשות"):
                    self.assertRegex(text, rf"\n## {heading}\n\n- \S")
                self.assertRegex(text.split("## מה אפשר לעשות")[1], r"\]\(https://(?:[\w-]+\.)*(?:knesset|moin|www)\.gov\.il/")
                self.assertRegex(text, r"\]\(mailto:[\w.]+@[\w.]+\.gov\.il\)")
                self.assertNotRegex(text, r"\bNone\b|\]\(\)")

    def test_every_treaty_and_order_without_a_text_has_a_page_with_its_files(self):
        for folder in FILES:
            for t in json.loads((folder / "without-text.json").read_text(encoding="utf-8")):
                with self.subTest(t["id"]):
                    text = (folder / f"{t['id']}.md").read_text(encoding="utf-8")
                    self.assertIn(missing.why(t["reason"]), text)
                    for url in t.get("files") or [t["url"]]:
                        self.assertIn(f"]({url})", text)

    def test_home_page(self):
        for given, home in (("http://www.dimona.muni.il/Pages/default.aspx", "http://www.dimona.muni.il"),
                            ("www.kadimazoran.org.il/", "http://www.kadimazoran.org.il"), ("https://rahat-muni.com/?lang=he", "https://rahat-muni.com"),
                            ("http://www.shimi.co.il/bustan1/", None), ("", None), (None, None)):
            self.assertEqual(missing.home_page(given), home)

    def test_no_law_with_a_text_is_marked(self):
        with_text = {p.stem for p in missing.laws.JSON_DIR.glob("*.json")}
        self.assertFalse(with_text & {p.stem for p in PAGES if p.parent == missing.laws.PAGES_DIR})


if __name__ == "__main__":
    unittest.main()
