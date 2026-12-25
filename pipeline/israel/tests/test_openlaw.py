#!/usr/bin/env python3
"""Offline tests: python pipeline/israel/tests/test_openlaw.py  (stdlib only)"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from common.frontmatter import split_frontmatter  # noqa: E402
from common.law_markdown import render_body  # noqa: E402
from common.law_model import Amendment, flatten, from_json, load, to_json, walk  # noqa: E402
from israel import parts  # noqa: E402
from israel.convert import JSON_DIR, LABELS, PAGES_DIR, corpus_of, linker, page_body, without_year  # noqa: E402
from israel.knesset import hebrew_year, pending_amendments  # noqa: E402
from israel.openlaw_parser import (  # noqa: E402
    RawPage, Unsupported, link_target, parse_page, resolve_links, spell_out_references, title_key)
from israel.tex import linear  # noqa: E402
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

    def test_same_name_other_year_is_not_linked(self):
        for title, linked in (('חוק אחר, תש"י-1950', True), ('חוק אחר, תשל"ז-1977', False)):
            law = parse_page(RawPage("חוק לדוגמה", PAGE, "9", "2026-01-01T00:00:00Z"), "https://example.org")
            resolve_links(law, {title_key("חוק אחר"): "77"}, {}, {"77": title})
            self.assertEqual("(./77.md#section-3)" in render(law), linked)

    def test_short_names_that_the_law_defines(self):
        """[text of the law, the target of its last link]"""
        funding, other = "חוק מימון מפלגות, התשל\"ג-1973", "חוק אחר, תש\"י-1950"
        for text, url in (
            (f"לפי [[=חוק המימון|סעיף 7ג ל{funding}]] וכן [[בסעיף 4(ב)(1) לחוק המימון]].", f"סעיף 4(ב)(1) ל{funding}"),
            (f"לפי [[{funding}]] (להלן - חוק המימון) וכן [[חוק המימון]].", funding),
            (f"לפי [[+|סעיף 5]] [[ל{funding}]].", "ל" + funding),
            # a name that is given again, two laws with one name, and a name for a law that is not the one linked
            (f"[[=חוק המימון|{funding}]] [[=חוק המימון|{other}]] [[סעיף 4 לחוק המימון]]", f"סעיף 4 ל{other}"),
            (f"[[{funding}]] (להלן - החוק) [[{other}]] (להלן - החוק) [[סעיף 4 לחוק]]", "סעיף 4 לחוק"),
            (f"[[{other}|{funding}]] (להלן - חוק המימון) [[סעיף 4 לחוק המימון]]", "סעיף 4 לחוק המימון"),
        ):
            law = parse_page(RawPage("חוק לדוגמה", PAGE.replace("לא יעשה אדם אחת מאלה:", text), "9", ""), "")
            spell_out_references(law)
            runs = next(n.runs for n in walk(law.body) if "מימון" in flatten(n.runs))
            self.assertEqual([r.url for r in runs if r.kind == "link"][-1], url)

    def test_lists_and_ranges(self):
        """[text of the law, the target of its last link]"""
        other = "חוק אחר, תש\"י-1950"
        for text, target in (
            ("לפי [[סעיפים 1]] [[או 1א]]", "#section-1א"),
            ("לפי [[סעיף 1א(א)(2) או (ב)]]", "#section-1א_א_2"),
            ("לפי [[סעיף 1א(א)(9)]]", "#section-1א_א"),  # no such paragraph: the closest
            (f"לפי [[סעיף 3(ב)(1) ל{other}]]", "./77.md#section-3_ב"),
            ("לפי [[סעיפים 1]] [[ו־1א עד 9]]", "#section-1א"),
            ('לפי [[בפסקה (1) או (2) להגדרה "תאגיד" שבסעיף 1א]]', "#section-1א"),
            ("לפי [[או 8]]", None),  # there is no such section
            (f"לפי [[+|3 עד 5]] [[ו־3 ל{other}]]", "./77.md#section-3"),
            (f"לפי [[{other}]], למעט [[-|סעיפים 3(ב) סיפה]]", "./77.md#section-3_ב"),
            (f"לפי [[{other}]] או [[חוק עלום]], למעט [[-|סעיף 3]]", "./77.md"),  # section 3 of the unknown law
            ("לפי [[התוספת]]", "#part-2"),
            ("לפי [[פרק זה]]", None),
        ):
            law = parse_page(RawPage("חוק לדוגמה", PAGE.replace("לא יעשה אדם אחת מאלה:", "אדם " + text), "9", ""), "")
            spell_out_references(law)
            resolve_links(law, {title_key("חוק אחר"): "77"}, {})
            runs = next(n.runs for n in walk(law.body) if flatten(n.runs).startswith("אדם לפי"))
            links = [linker({"77": {"section-3", "section-3_ב"}})(r) for r in runs if r.kind == "link"]
            self.assertEqual(links[-1] if links else None, target, text)

    def test_parts(self):
        items = [(1, "פרק א': כללי", "p1"), (2, "סימן א': מטרה", "p2"), (1, "פרק שני: רישוי", "p3"),
                 (2, "סימן א': בקשה", "p4"), (2, "סימן ב'", "p5"), (1, "תוספת ראשונה", "p6"), (2, "טופס 5", "p7"),
                 (1, "תוספת שנייה", "p8"), (2, "פרק ג'", "p9")]
        found = parts.headings(items)
        for text, target in (("בפרק ב'", "p3"), ("סימן א' לפרק א'", "p2"), ("פרק ב סימן א", "p4"), ("סימן א'", None),
                             ("התוספת השניה", "p8"), ("טופס 5 שבתוספת הראשונה", "p7"), ("בתוספת", None),
                             ("פרק ג'", None), ("פרק ד'", None)):
            self.assertEqual(parts.find(parts.reference(text), found), target, text)
        self.assertEqual(parts.find(parts.reference("סימן א'"), found, (("סימן", "2"), ("פרק", "2"))), "p4")
        for text in ("סימנים א' ו-ב'", "פרק ד לכללים האחרים", "אותו סעיף"):
            self.assertIsNone(parts.reference(text), text)

    def test_ambiguous_names_are_not_link_targets(self):
        self.assertEqual(corpus_of({"1": "חוק א", "2": "חוק ב", "3": "חוק ב"}), {title_key("חוק א"): "1"})
        self.assertEqual(without_year('חוק התקציב לשנת 2004, התשס"ד-2004'), "חוק התקציב לשנת 2004")

    def test_mdx_specials_are_escaped(self):
        self.assertIn(r"\{ראשון\}", render(parse()))

    def test_history_repeats_volume(self):
        self.assertEqual([a.citation for a in parse().history],
                         ['ס"ח תש"ס, 10', 'תשס"א, 20', 'תשס"א, 25'])

    def test_unknown_constructs_are_refused(self):
        for bad in ("{{תבנית|x}}", "<math>\\vec{x}</math>", "[[קובץ:a.pdf]]", "<s>לא נסגר"):
            with self.subTest(bad), self.assertRaises(Unsupported):
                parse(PAGE.replace("[[תאגיד]]", bad))


LAYOUT = """== תוספת שניה ==
@ 5. מכסות
: (א) לפי הטבלה:
:: (1) להלן:
{|
! rowspan="2" | הילד !! colspan="2" | השנה
|-
! 1994 !! 1995
|-
| השלישי || 0.55 || [[סעיף 1|0.35]]
|}
:: (2) המשך.
: {{עמודות|2|1. תפוח {{ש}} 2. אגס}}
: {|
| width=30px | תיאור || [[Image:A flag.png|250px]]
|}

=== טורים ===
: {{טורים שווים ממורכז | טור א' | טור ב' }}
@ (תיקון: ק"ת תשע"א) : {{טורים שווים | חוק ראשון |
: תקנות אלף
: תקנות בית }}
@ : {{טורים שווים | חוק שני | }}

<פרסום>"""


class Layout(unittest.TestCase):
    def setUp(self):
        self.source = PAGE.replace("<פרסום>", LAYOUT)
        self.law = parse(self.source)
        self.section = next(n for n in self.law.body if n.number == "5.")

    def test_everything_survives_validation(self):
        self.assertEqual(validate(self.law, self.source, render(self.law), "42"), [])

    def test_merged_cells(self):
        first, second = self.section.children[0].children  # the table does not end (א)
        table = first.children[0]
        self.assertEqual(second.number, "(2)")
        self.assertEqual((table.spans, table.header_rows), ([[0, 0, 1, 2], [0, 1, 2, 1]], 2))
        self.assertIn('<th rowSpan="2">הילד</th><th colSpan="2">השנה</th></tr><tr><th>1994</th>', render(self.law))

    def test_merged_cells_that_shift_columns_are_refused(self):
        with self.assertRaises(Unsupported):
            parse(self.source.replace('colspan="2"', 'colspan="3"'))

    def test_column_list_becomes_numbered_items(self):
        self.assertEqual([(n.number, flatten(n.runs)) for n in self.section.children[1:3]],
                         [("1.", "תפוח"), ("2.", "אגס")])

    def test_picture_is_linked(self):
        self.assertIn("[איור](https://he.wikisource.org/wiki/File:A_flag.png)", render(self.law))

    def test_two_column_rows_form_one_table(self):
        table = self.law.body[-1]
        self.assertEqual((table.kind, table.header_rows), ("table", 1))
        self.assertEqual([[flatten(c) for c in row] for row in table.rows],
                         [["טור א'", "טור ב'"],
                          ['חוק ראשון (תיקון: ק"ת תשע"א)', "\nתקנות אלף\nתקנות בית".strip()],
                          ["חוק שני", ""]])


class MoreLayout(unittest.TestCase):
    def check(self, block: str):
        source = PAGE.replace("<פרסום>", block + "\n\n<פרסום>")
        law = parse(source)
        self.assertEqual(validate(law, source, render(law), "42"), [])
        return law, render(law)

    def test_chemistry_units_and_formula(self):
        _, md = self.check('@ 9. : CO<sub>2</sub> עד <span dir="ltr">3×10<sup>-8</sup> W</span>\n'
                           ": <math>\\left( B - A \\right) \\times \\frac{A}{B}</math>\n"
                           ": {{שבר | כיוון=rtl | שעות {{ש}} בחודש | {{בלוק | ימים}} }}")
        self.assertIn("CO<sub>2</sub>", md)
        self.assertIn("10<sup>-8</sup>", md)
        self.assertIn("(B − A) × (A ÷ B)", md)
        self.assertIn("(שעות בחודש) ÷ ((ימים))", md)

    def test_formula_in_one_line(self):
        for tex, text in {r"\frac{a+b}{c_{t}^{2}}": "(a+b) ÷ c<sub>t</sub><sup>2</sup>", r"\sqrt{x}": "√", r"3 \times 4": "×"}.items():
            with self.subTest(tex):
                self.assertIn(text.replace(" ", ""), linear(tex).replace(" ", "").replace("\u2066", "").replace("\u2069", ""))
        with self.assertRaises(ValueError):
            linear(r"\vec{x}")

    def test_slips_of_the_source_are_mended(self):
        _, md = self.check('@ 9. : חדש{{כ}}</s> סוף\u200b\n'
                             '@ 10. : {|\n! colspan=”2” | מספרים\n|-\n| 200<span dir="ltr">≤t</span> || ב\n|}')
        self.assertIn('<th colSpan="2">', md)

    def test_less_than_sign_is_text(self):
        _, md = self.check('@ 9. : {|\n! א !! <span dir="ltr">200<t≤500</span>\n|-\n| 1 || 2\n|}')
        self.assertIn(r"200\<t≤500", md)

    def test_numbered_column_rows_get_a_number_column(self):
        law, _ = self.check("@ : {{טורים שווים ממורכז | <u>הגוף</u> | המידע}}\n"
                            "@ 1. : {{טורים שווים | איגוד | שם}}\n@ 2. : {{טורים שווים | חברה | מען}}")
        self.assertEqual([[flatten(c) for c in row] for row in law.body[-1].rows],
                         [["", "הגוף", "המידע"], ["1.", "איגוד", "שם"], ["2.", "חברה", "מען"]])

    def test_formula_with_subscripts_and_fractions(self):
        _, md = self.check("@ 9. : <math>\\frac{\\mathrm{q}_1}{\\mathrm{Qu}_{1}} + \\cdots</math>\n"
                           ": {{משמאל לימין|50% × {{sfrac|גודל=100%|{{מוקטן|a b}}|c}}}}")
        self.assertIn("\u2066(q<sub>1</sub> ÷ Qu<sub>1</sub>) + ⋯\u2069", md)
        self.assertIn("\u206650% × (a b) ÷ (c)\u2069", md)

    def test_struck_publication_and_indented_cells(self):
        source = PAGE.replace("((25|תיקון מס' 2))", "((<s>25 {{מוקטן|(אנגלית)}}</s>|ביטול))").replace(
            "<פרסום>", "@ 9. : כך:\n{|\n| <עוגן פרט 1> : א || :: ב {{ש}} : ג\n|}\n\n<פרסום>")
        law = parse(source)
        self.assertEqual(validate(law, source, render(law), "42"), [])
        self.assertIn("- <del>תשס\"א, 25 (אנגלית)</del> – ביטול", render(law))
        self.assertIn("| א | ב <br/> ג |", render(law))

    def test_table_inside_a_cell(self):
        law, md = self.check("@ 9. : כך:\n{|\n! א !! ב\n|-\n| ראשון || שני:\n: {| dir=\"ltr\"\n! X !! Y\n|-\n"
                             "| 1 || [[חוק אחר|קישור]]\n|}\n: (2) המשך\n|-\n| סוף || תא\n|}")
        self.assertIn("<td>שני:<table><thead><tr><th>X</th><th>Y</th></tr></thead><tbody><tr><td>1</td>"
                      "<td>[קישור](./77.md)</td></tr></tbody></table>(2) המשך</td></tr><tr><td>סוף</td>", md)
        self.assertEqual(to_json(from_json(to_json(law))), to_json(law))

    def test_table_after_a_provision_number(self):
        law, _ = self.check("@ 9. : כך:\n:: (2) {| width=\"100%\"\n! א !! ב\n|-\n| : 1 || 2\n|}\n: (ב) המשך")
        section = law.body[-1]
        self.assertEqual(section.children[0].children[0].children[0].kind, "table")
        self.assertEqual(section.children[1].number, "(ב)")

    def test_terms_glossary_and_comparison_table(self):
        _, md = self.check("== מונחים ==\n{{עמודות|2|{{דוכיווני|אָבֵד|Perishable}}\n{{דוכיווני|ערר|Appeal}}}}\n"
                           "@ 9. :\n<לוח_השוואה>\n1 | הושמט\n2 | ((14))\n</>")
        self.assertIn("- אָבֵד – Perishable", md)
        self.assertIn("| 2 | <small>14</small> |", md)

    def test_link_the_source_forgot_to_close(self):
        _, md = self.check("@ 9. : לפי [[סעיפים 10 עד 12], [[סעיף 1א]] ו[[סעיף 26, [[סעיף 1א]]")
        self.assertIn("לפי סעיפים 10 עד 12, [סעיף 1א](#section-1א) וסעיף 26, [סעיף 1א](#section-1א)", md)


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
                self.assertEqual(split_frontmatter(page)[1], page_body(law, linker({})))


if __name__ == "__main__":
    unittest.main()
