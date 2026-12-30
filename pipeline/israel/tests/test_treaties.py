"""Run: python -m unittest discover -s pipeline/israel/tests"""
import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "pipeline"))

from common.law_model import Run  # noqa: E402
from israel import treaties  # noqa: E402

TEXTS = {p.stem: p.read_text(encoding="utf-8") for p in treaties.PAGES_DIR.glob("*.md") if p.stem not in {"index", "page"}}
MISSING = {i for i, text in TEXTS.items() if "\nmissing_text: true\n" in text[:3000]}
TEXTS = {i: text for i, text in TEXTS.items() if i not in MISSING}
OTHERS = json.loads((treaties.PAGES_DIR / "without-text.json").read_text(encoding="utf-8"))


def para(text, mark="", **more):
    return treaties.Para([Run(text)], mark, **more)


class Index(unittest.TestCase):
    def test_days(self):
        self.assertEqual(treaties.day("רודוס, 24.2.49", 1), "1949-02-24")
        self.assertEqual(treaties.day("ירושלים, 1.8.2000", 1400), "2000-08-01")
        self.assertIsNone(treaties.day("רומא, 23.10.1069", 831))  # a slip in the index
        self.assertIsNone(treaties.day("ירושלים, 2.5.1976 תל אביב, 26.5.1976", 833))
        self.assertIsNone(treaties.day("ירושלים, 2.5.05", 1500))

    def test_names_are_turned_back(self):
        self.assertEqual(treaties.turned("קוריאה, הרפובליקה של"), "קוריאה")
        self.assertEqual(treaties.turned("רוסית, הפדרציה ה"), "רוסיה")
        self.assertEqual(treaties.turned("מכס, פישוט נהלים"), "מכס, פישוט נהלים")

    def test_a_row_about_another_treaty_is_not_taken(self):
        row = {"name": "הסכם כללי לשיתוף פעולה טכני בין ישראל וארצות הברית של אמריקה לפי סעיף 4", "party": "ארצות הברית"}
        self.assertIsNone(treaties.matching("אמנה בדבר אזרחותה של אשה נשואה", [row]))
        row = {"name": "ישראל-הולנד: הסכם סחר", "party": "הולנד"}
        self.assertEqual(treaties.matching("הסכם סחר בין מדינת ישראל ובין ממלכת הולנד בדבר חילופי סחורה", [row]), row)


class Structure(unittest.TestCase):
    def test_headings_and_levels(self):
        nodes = treaties.build([
            para("סעיף 1", centred=True), para("הגדרות", centred=True), para("באמנה זו:", "1."), para("צד", "(א)"),
            para("מי שנשלט בידי אדם אשר:", "(ב)"), para("תושב", "(א)"), para("סוף", "2.")])
        self.assertEqual("".join(r.text for r in nodes[0].title), "סעיף 1 – הגדרות")
        first, second = nodes[1:]
        self.assertEqual([c.number for c in first.children], ["(א)", "(ב)"])
        self.assertEqual([c.number for c in first.children[1].children], ["(א)"])
        self.assertEqual(second.number, "2.")

    def test_the_check_sees_a_lost_word_and_a_lost_number(self):
        page = "# שם\n\n- **1.** הצדדים יודיעו בתוך 30 ימים"
        self.assertEqual(treaties.differences(page, "1. הצדדים יודיעו בתוך 30 ימים", True), [])
        self.assertEqual(treaties.differences(page, "1. הצדדים לא יודיעו בתוך 30 ימים", True), ["לא"])
        self.assertEqual(treaties.differences(page, "1. הצדדים יודיעו בתוך 90 ימים", True), ["30", "90"])


class Pages(unittest.TestCase):
    def test_every_listed_treaty_has_text_or_a_link(self):
        self.assertGreater(len(TEXTS), 140)
        self.assertGreater(len(TEXTS) + len(OTHERS), 1200)
        self.assertEqual(MISSING, {t["id"] for t in OTHERS})
        self.assertTrue(all(f.startswith("https://www.gov.il/") for t in OTHERS for f in t["files"]))

    def test_pages_hold_hebrew_text_and_nothing_misread(self):
        for name, text in TEXTS.items():
            with self.subTest(name):
                body = text.split("\n# ", 1)[1]
                self.assertGreater(len(re.findall("[א-ת]", body)), 300)
                self.assertNotRegex(body, "[\ue000-\uf8ff]|\\(cid:")
                self.assertNotRegex(body, r"(?m)^ *- (?:\*\*)?[א-ת\d]{1,2}\((?!\S{1,3}\)|1,3Benzo)")  # a parenthesis the wrong way round
                self.assertNotRegex(body, r"כתבי אמנה, \d+, כרך|ISSN")

    def test_known_treaty(self):
        text = TEXTS["1562aa"]  # against corruption
        self.assertIn("number: 1562", text)
        self.assertIn("signed: 2005-11-29", text)
        articles = [int(n) for n in re.findall(r"^#+ סעיף (\d+)", text, re.M)]
        self.assertEqual(articles, [*range(1, 25), 24, *range(26, 72)])  # the official text numbers article 25 as 24


if __name__ == "__main__":
    unittest.main()
