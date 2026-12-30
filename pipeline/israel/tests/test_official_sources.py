#!/usr/bin/env python3
"""Offline tests: python pipeline/israel/tests/test_official_sources.py"""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from common.law_markdown import render_body  # noqa: E402
from common.law_model import Amendment, Law, Source  # noqa: E402
from israel import import_orders as orders  # noqa: E402
from israel.crosscheck import File, compare, read  # noqa: E402
from israel.gazette import booklet_url  # noqa: E402

OFFICIAL = ["בעל עסק יגיש לרשות בקשה לרישיון בתוך 30 ימים", "מיום פתיחת העסק ולא יאוחר משלושה חודשים אחרי האישור"]
DIGITAL, SCAN = "https://fs.knesset.gov.il/20/law/20_lsr_345678.pdf", "https://fs.knesset.gov.il/5/law/5_lsr_1234.pdf"


def findings(ours: str, official: list[str] = OFFICIAL, url: str = DIGITAL) -> list[tuple[str, str, str]]:
    known = set(" ".join([ours, *official]).split())
    return compare(read([ours]), [File(url, [read(official)])], known)


class CrossCheck(unittest.TestCase):
    def test_the_same_words(self):
        self.assertEqual(findings("בעל עסק יגיש לרשות בקשה לרישיון בתוך 30 ימים"), [])

    def test_another_word_is_found_with_the_official_one(self):
        (kind, ours, official), = findings("בעל עסק יגיש למועצה בקשה לרישיון בתוך 30 ימים")
        self.assertEqual((kind, official), ("differs", "לרשות"))
        self.assertIn("[למועצה]", ours)

    def test_another_number(self):
        self.assertEqual([f[0] for f in findings("בעל עסק יגיש לרשות בקשה לרישיון בתוך 60 ימים")], ["number"])

    def test_words_that_no_file_has(self):
        self.assertEqual([f[0] for f in findings("הוראה חדשה לגמרי שאיש לא פרסם")], ["not_found"])

    def test_a_slip_of_a_scan_is_no_finding(self):
        ours = "ולא יאוחר משלושה חודשים אחרי מתן האישור לעסק"
        official = ["ולא יאוחר משלושה חורשים אחרי מתן האישור לעסק"]
        self.assertEqual([f[0] for f in findings(ours, official, SCAN)], ["scan"])
        self.assertEqual([f[0] for f in findings(ours, official, DIGITAL)], ["differs"])


class Publications(unittest.TestCase):
    def test_booklet(self):
        url = booklet_url('ק"ת תשס"ח', "6690")
        self.assertRegex(url, r"^https://free-justice\.openapi\.gov\.il/.*/Documents/.+=$")  # the file itself, where the list has it
        self.assertIsNone(booklet_url('ס"ח תשס"ח', "2100"))

    def history(self, first: str) -> str:
        law = Law("1", "israel", "he", "חוק הדוגמה, התש\"ס-2000", "consolidated", Source("", "", "", "", "", ""))
        law.history = [Amendment("א", first, "https://a"), Amendment("ב", "תיקון", None)]
        labels = {"history": "מקורות", "amended": "תיקונים"}
        return render_body(law, orders.LABELS | labels, lambda run: None, nest_history=True)

    def test_amendments_stand_under_the_law(self):
        self.assertIn("\n  - ב – תיקון", self.history("חוק הדוגמה"))

    def test_nothing_stands_under_another_publication(self):
        self.assertIn("\n- ב – תיקון", self.history("נוסח אחר לגמרי"))


class Orders(unittest.TestCase):
    def test_typed_order(self):
        section, signed = orders.typed("# 1. שכר | הודעה\n(א) בעד –\n> (1) בקשה 891\n>> (א) שנייה 445\n(ב) סוף\n---\nחתימה")
        self.assertEqual((section.number, section.amended_by), ("1.", "הודעה"))
        self.assertEqual([c.number for c in section.children], ["(א)", "(ב)"])
        self.assertEqual(section.children[0].children[0].children[0].number, "(א)")
        self.assertEqual(signed.runs[0].text, "חתימה")

    def test_a_word_that_the_file_does_not_have(self):
        import zipfile
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "a.docx"
            with zipfile.ZipFile(path, "w") as z:
                z.writestr("word/document.xml", "<w:p><w:t>שכר </w:t><w:t>טרחה 891</w:t></w:p>")
            self.assertEqual(orders.check_typed(path, "# 1. שכר טרחה\n891"), [])
            self.assertEqual(orders.check_typed(path, "שכר טרחה 892"), ["892"])

    def test_order_of_amendments(self):
        titles = ['צו (תיקון מס\' 3), התשע"ו-2016', 'צו (תיקון), התשע"ו-2016', 'צו (תיקון), התשע"ו-2015', 'צו (תיקון), התשע"ה 2015']
        self.assertEqual(sorted(titles, key=orders.place), titles[::-1])


if __name__ == "__main__":
    unittest.main()
