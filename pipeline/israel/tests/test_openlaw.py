#!/usr/bin/env python3
"""Offline tests: python pipeline/israel/tests/test_openlaw.py  (stdlib only)"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from common.frontmatter import split_frontmatter  # noqa: E402
from common.law_markdown import render_body  # noqa: E402
from common.law_model import Amendment, flatten, load, to_json  # noqa: E402
from israel.convert import JSON_DIR, LABELS, PAGES_DIR, linker  # noqa: E402
from israel.knesset import hebrew_year, pending_amendments  # noqa: E402
from israel.openlaw_parser import (  # noqa: E402
    RawPage, Unsupported, link_target, parse_page, resolve_links, title_key)
from israel.validate import validate  # noqa: E402

PAGE = """<שם> חוק לדוגמה, תש"ס-2000

<מאגר 42 תיקון 7 תקן 1 קוד x>

<מקור> ((ס"ח תש"ס, 10|חוק לדוגמה|15:300001)); ((תשס"א, 20|תיקון|15:300002)), ((25|תיקון מס' 2)).

== פרק א': כללי ==

@ 1. הגדרות
: בחוק זה -
:- "אדם" - לרבות [[תאגיד]];

@ 1א. חובה (תיקון: תשס"א)
: (א) לא יעשה אדם אחת מאלה:
:: (1) פעולה לפי [[סעיף 1]];
:: (2) (((נמחקה);))
: (ב) <s>הוראה שבוטלה.</s>
: (ג) האמור [[בסעיף 3 לחוק אחר, תש"י-1950]] יחול.

== תוספת ==
@ 1. : פרט {{מוקטן|קטן}} {ראשון}

<פרסום> נתקבל בכנסת.

<חתימות>
* פלונית אלמונית, ראש הממשלה
"""


def parse(content: str = PAGE):
    law = parse_page(RawPage("חוק לדוגמה", content, "9", "2026-01-01T00:00:00Z"), "https://example.org")
    resolve_links(law, {title_key("חוק אחר"): "77"}, {})
    return law


def render(law):
    return render_body(law, LABELS, linker({"77": {"section-3"}}))


class Parser(unittest.TestCase):
    def test_structure(self):
        law = parse()
        self.assertEqual([n.anchor for n in law.body],
                         ["part-1", "section-1", "section-1א", "part-2", "schedule-1-section-1"])
        sec = law.body[2]
        self.assertEqual((sec.number, flatten(sec.title), sec.amended_by), ("1א.", "חובה", 'תשס"א'))
        self.assertEqual([c.number for c in sec.children], ["(א)", "(ב)", "(ג)"])
        self.assertEqual([c.number for c in sec.children[0].children], ["(1)", "(2)"])
        self.assertEqual(law.body[1].children[0].children, [])
        self.assertEqual(law.body[1].children[1].kind, "definition")

    def test_struck_and_editorial_text_stay_marked(self):
        md = render(parse())
        self.assertIn("<del>הוראה שבוטלה.</del>", md)
        self.assertIn("<small>(נמחקה);</small>", md)

    def test_links(self):
        md = render(parse())
        self.assertIn("[סעיף 1](#section-1)", md)
        self.assertIn("(./77.md#section-3)", md)
        self.assertNotIn("[תאגיד]", md)  # unknown target: plain text, never a guess
        self.assertEqual(link_target("סעיף 5", "סעיף 5"), (None, "5"))
        self.assertEqual(link_target("13", "13"), (None, None))

    def test_mdx_specials_are_escaped(self):
        self.assertIn(r"\{ראשון\}", render(parse()))

    def test_history_repeats_volume(self):
        self.assertEqual([a.citation for a in parse().history],
                         ['ס"ח תש"ס, 10', 'תשס"א, 20', 'תשס"א, 25'])

    def test_unknown_constructs_are_refused(self):
        for bad in ("{{תבנית|x}}", "<math>x</math>", "[[קובץ:a.png]]", "<s>לא נסגר"):
            with self.subTest(bad), self.assertRaises(Unsupported):
                parse(PAGE.replace("[[תאגיד]]", bad))


class Validation(unittest.TestCase):
    def test_clean(self):
        law = parse()
        self.assertEqual(validate(law, PAGE, render(law), "42"), [])

    def test_lost_text_wrong_law_and_bad_markdown_are_caught(self):
        law = parse()
        md = render(law)
        self.assertTrue(validate(law, PAGE, md, "43"))
        self.assertTrue(validate(law, PAGE, md.replace("פעולה", ""), "42"))
        law.body[2].children.pop()
        self.assertTrue(validate(law, PAGE, md, "42"))


class Register(unittest.TestCase):
    def test_hebrew_year(self):
        self.assertEqual(hebrew_year('ס"ח תשי"ח, 69'), 5718)
        self.assertEqual(hebrew_year('התש"ף'), 5780)

    def test_only_newer_unmatched_amendments_are_pending(self):
        history = [Amendment('ס"ח תשי"ח, 69'), Amendment('תשפ"ג, 548')]
        def bill(date, page):
            return {"id": 1, "name": f"{date}", "date": date, "page": page}
        known = [bill("1958-02-20", 69), bill("2001-01-01", 5), bill("2023-07-26", 548)]
        self.assertEqual(pending_amendments(known, history), [])
        late = pending_amendments(known + [bill("2025-04-01", 434)], history)
        self.assertEqual([a.citation for a in late], ["2025-04-01"])


class Published(unittest.TestCase):
    def test_pages_match_their_json(self):
        """The JSON is canonical: each committed page must be exactly what it renders to."""
        files = sorted(JSON_DIR.glob("*.json"))
        self.assertTrue(files)
        for path in files:
            with self.subTest(path.stem):
                law = load(path)
                self.assertEqual(to_json(law), path.read_text(encoding="utf-8"))
                page = (PAGES_DIR / f"{path.stem}.md").read_text(encoding="utf-8")
                self.assertEqual(split_frontmatter(page)[1], render_body(law, LABELS, linker({})))


if __name__ == "__main__":
    unittest.main()
