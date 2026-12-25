#!/usr/bin/env python3
"""Offline tests: python pipeline/israel/tests/test_regulations.py  (stdlib only)"""
from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from common.frontmatter import split_frontmatter  # noqa: E402
from israel import regulations as regs  # noqa: E402
from israel.knesset import booklet  # noqa: E402
from israel.openlaw_parser import RawPage, all_runs, link_runs, parse_page, resolve_links, spell_out_references  # noqa: E402

PAGE = """<שם> תקנות לדוגמה, התש"ס-2000

<מאגר תקן 2135813 קוד x>

<מקור> ((ק"ת תש"ס, 10|תקנות לדוגמה|6927)).

<מבוא> בתוקף סמכותי לפי [[+|סעיפים 14ו]] [[+|ו-37]] [[=החוק|לחוק ראשון, התש"ן-1990]] (להלן - החוק), ולפי [[+|סעיף 2]] [[לפקודה שניה, 1940]], ובאישור הוועדה לפי [[סעיף 9 לחוק שלישי]], אני מתקין תקנות אלה:

@ 1. הגדרות
: כאמור [[בסעיף 14ה(ד) לחוק]] [[ובתקנה 2(א)]].
@ 2. תחולה
: (א) טקסט.
"""
LAWS = {"חוק ראשון": "1", "פקודה שניה": "2", "חוק שלישי": "3"}


class Links(unittest.TestCase):
    def setUp(self):
        self.law = parse_page(RawPage("x", PAGE, "1", "t"), "u")
        spell_out_references(self.law)
        resolve_links(self.law, LAWS, {})

    def test_short_names_and_continued_references(self):
        got = [(r.law, r.section) for _, runs in all_runs(self.law.preamble + self.law.body) for r in link_runs(runs)]
        self.assertEqual(got[:3], [("1", "section-14ו"), ("1", "section-37"), ("1", None)])
        self.assertEqual(got[-2:], [("1", "section-14ה_ד"), (None, "section-2_א")])

    def test_a_law_with_a_new_name(self):
        """The old name leads to the address of the new one: the section counts, but not that of another law."""
        for title, section in (("חוק הוגן, התש\"ן-1990", "section-14ו"), ("חוק הוגן, התשס\"ה-2005", None),
                               ("פקודה הוגנת", None)):
            law = parse_page(RawPage("x", PAGE, "1", "t"), "u")
            spell_out_references(law)
            resolve_links(law, {}, {"חוק ראשון": "https://a"}, on_site=lambda url: (title, []))
            run = next(r for _, runs in all_runs(law.preamble) for r in link_runs(runs))
            self.assertEqual((run.url, run.section), ("https://a", section))

    def test_enabling_laws_stop_at_the_approvals(self):
        self.assertNotIn("3", regs.enabling_laws(self.law, {"laws": []}))
        self.assertEqual(regs.enabling_laws(self.law, None)[0], "1")


class Expiry(unittest.TestCase):
    def test_only_a_stated_day_or_note_counts(self):
        past = ": תוקפן של תקנות אלה עד יום כ\"ח בניסן התשפ\"ו (15 באפריל 2026)."
        self.assertEqual(regs.expiry(past), (True, "2026-04-15"))
        self.assertEqual(regs.expiry(past.replace("2026", "2999")), (False, ""))
        self.assertEqual(regs.expiry(past + "\n: ((התוקף הוארך))"), (False, ""))
        self.assertEqual(regs.expiry(": תוקף תקנות אלה לשנה מיום פרסומן."), (False, ""))
        self.assertEqual(regs.expiry("((תקנות לדוגמה, התשס״א–2001 פקעו והוחלפו))"), (True, ""))
        self.assertEqual(regs.expiry("@ 6. : (((פקעה).))"), (False, ""))


class Published(unittest.TestCase):
    def test_links_between_pages_lead_somewhere(self):
        root = regs.laws.ROOT
        there = {f"{d}/{p.stem}" for d in ("laws/israel", "regulations/israel") for p in (root / d).glob("[0-9]*.md")}
        self.assertGreater(len(there), 5000)
        broken = []
        for page in there:
            text = (root / f"{page}.md").read_text(encoding="utf-8")
            links = {m[1] or f"{page.rsplit('/', 1)[0]}/{m[2]}"
                     for m in re.finditer(r"\]\((?:\.\./\.\./([a-z]+/israel/\d+)|\./(\d+))\.md", text)}
            links |= {f"laws/israel/{i}" for i in re.findall(r'^  - "(\d+)"$', split_frontmatter(text)[0], re.M)}
            broken += [(page, link) for link in links - there]
        self.assertEqual(broken, [])


class Booklet(unittest.TestCase):
    def test_only_the_series_that_the_gazette_search_finds(self):
        self.assertEqual(booklet({"PublicationSeriesID": 370, "MagazineNumber": "5898"}), "5898")
        self.assertEqual(booklet({"PublicationSeriesID": 375, "MagazineNumber": "1129"}), "")
        self.assertEqual(booklet({"PublicationSeriesID": 370, "MagazineNumber": None}), "")


if __name__ == "__main__":
    unittest.main()
