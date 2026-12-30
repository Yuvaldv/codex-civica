#!/usr/bin/env python3
"""Offline tests: python pipeline/israel/tests/test_municipal.py  (stdlib only)"""
from __future__ import annotations

import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from common.law_markdown import render_body  # noqa: E402
from common.law_model import Source  # noqa: E402
from israel import gazette, municipal  # noqa: E402
from israel.docx_bylaw import W, mend, parse, verify  # noqa: E402
from israel.openlaw_parser import Unsupported  # noqa: E402

NS = f'xmlns:w="{W[1:-1]}"'
STYLES = ["heading 1", "#איזכור", "#הסמכה", "#כותרתסעיף", "#תיקונים", "#מספר סעיף", "#הגדרות", "#רמה1", "#רמה2", "#-פרק"]


def docx(*paragraphs: tuple[str, str], extra: str = "") -> Path:
    styles = "".join(f'<w:style w:styleId="s{i}"><w:name w:val="{n}"/></w:style>' for i, n in enumerate(STYLES))
    body = "".join(f'<w:p><w:pPr><w:pStyle w:val="s{STYLES.index(s)}"/></w:pPr><w:r><w:t>{t}</w:t></w:r></w:p>'
                   for s, t in paragraphs)
    path = Path(tempfile.mkstemp(suffix=".docx")[1])
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("word/styles.xml", f"<w:styles {NS}>{styles}</w:styles>")
        z.writestr("word/document.xml", f"<w:document {NS}><w:body>{body}{extra}</w:body></w:document>")
    return path


BYLAW = (("heading 1", 'חוק עזר לדוגמה (חניה), תשכ"ד1964-'),
         ("#איזכור", 'פורסם: ק"ת 1532, תשכ"ד )16.1.1964(, עמ\' 619'),
         ("#הסמכה", "בתוקף סמכותה מתקינה המועצה חוק עזר זה:"),
         ("#כותרתסעיף", "הגדרות"), ("#תיקונים", '(תיקון התשפ"ג)'),
         ("#מספר סעיף", "1. בחוק עזר זה -"), ("#הגדרות", '"דרך" - כל אחת מאלה:'), ("#רמה2", ")1( רחוב;"),
         ("#כותרתסעיף", "איסור"), ("#מספר סעיף", "2. (א) לא יחנה אדם."), ("#רמה1", "(ב) (1) פטור לנכה."),
         ("#-פרק", "תוספת"), ("#מספר סעיף", "1. אגרה"))


class Parse(unittest.TestCase):
    def test_structure(self):
        law, raw = parse(docx(*BYLAW), "1", Source("", "", "", "", "", ""))
        page = render_body(law, municipal.LABELS, lambda r: None)
        self.assertEqual(law.title, 'חוק עזר לדוגמה (חניה), תשכ"ד-1964')
        self.assertEqual(municipal.published(law), "1964-01-16")
        for line in ('## 1\\. הגדרות <span id="section-1" />', '> תיקונים: התשפ"ג', '- "דרך" - כל אחת מאלה:',
                     "  - **(1)** רחוב;", "- **(א)** לא יחנה אדם.", "- **(ב)**", "  - **(1)** פטור לנכה.",
                     '### 1\\. <span id="section-1-2" />'):
            self.assertIn(line, page.splitlines())
        self.assertEqual(verify(raw, page), [])

    def test_a_title_that_lost_its_number(self):
        law, raw = parse(docx(("heading 1", 'חוק עזר לדוגמה (מפגעים), תשכ"ד-1964'), ("#כותרתסעיף", "הגדרות"), ("#מספר סעיף", "1. בחוק עזר זה"),
                              ("#כותרתסעיף", "איסור"), ("#רמה1", "2. לא יגרום אדם מפגע."), ("#כותרתסעיף", "עונש"), ("#רמה1", "7. דינו קנס.")),
                         "1", Source("", "", "", "", "", ""))
        page = render_body(law, municipal.LABELS, lambda r: None)
        self.assertIn('## 2\\. איסור <span id="section-2" />', page.splitlines())
        self.assertNotIn("## 7", page)  # it does not follow
        self.assertEqual(verify(raw, page), [])

    def test_brackets_in_display_order(self):
        for text, want in ((")א( בנזין, בנזן ((C6H6, נפט", "(א) בנזין, בנזן (C6H6), נפט"), ("(ה( )1( רכב", "(ה) (1) רכב"), (")ח( (1( לא יספל", "(ח) (1) לא יספל"),
                           ("(א) רגיל (ב) עוד", "(א) רגיל (ב) עוד"), ("1) אחד", "1) אחד")):
            self.assertEqual(mend(text), want)

    def test_a_file_of_another_town(self):
        self.assertFalse(municipal.same_bylaw('חוק עזר לדימונה (סלילת רחובות), התשפ"ג-2023', 'חוק עזר לתל מונד (סלילת רחובות), התשס"ט-2009', "דימונה"))
        self.assertTrue(municipal.same_bylaw('חוק עזר לנצרת עילית (שילוט), התשע"ט-2019', 'חוק עזר לנוף הגליל (שילוט), התשע"ט-2019', "נוף הגליל"))

    def test_the_check_sees_a_lost_and_an_added_word(self):
        law, raw = parse(docx(*BYLAW), "1", Source("", "", "", "", "", ""))
        page = render_body(law, municipal.LABELS, lambda r: None)
        self.assertTrue(verify(raw, page.replace("לנכה", "")))
        self.assertTrue(verify(raw, page + "מילה"))

    def test_what_would_lose_text_is_refused(self):
        with self.assertRaises(Unsupported):
            parse(docx(*BYLAW, extra="<w:p><w:r><w:rPr><w:vanish/></w:rPr><w:t>סמוי</w:t></w:r></w:p>"), "1",
                  Source("", "", "", "", "", ""))
        with self.assertRaises(Unsupported):  # a number LibreOffice does not print
            numbered = '<w:p><w:pPr><w:numPr><w:numId w:val="3"/></w:numPr></w:pPr><w:r><w:t>טקסט</w:t></w:r></w:p>'
            with mock.patch("israel.docx_bylaw.plain_text", return_value=""):
                parse(docx(*BYLAW, extra=numbered), "1", Source("", "", "", "", "", ""))

    def test_pictures_and_struck_words(self):
        extra = ("<w:p><w:r><w:drawing/></w:r></w:p><w:p><w:r><w:pict><blip/></w:pict></w:r></w:p>"
                 "<w:p><w:r><w:rPr><w:strike/></w:rPr><w:t>נמחק</w:t></w:r></w:p>")
        law, raw = parse(docx(*BYLAW, extra=extra), "1", Source("", "", "", "", "", ""))
        page = render_body(law, municipal.LABELS, lambda r: None)
        self.assertEqual(page.count("תמונה, תרשים או נוסחה"), 1)  # the empty frame says nothing
        self.assertIn("<del>נמחק</del>", page)
        self.assertEqual(verify(raw, page), [])

    def test_the_number_of_a_note_is_not_an_automatic_number(self):
        extra = ('<w:p><w:pPr><w:pStyle w:val="s5"/><w:numPr><w:numId w:val="1"/></w:numPr></w:pPr><w:r><w:t>לא יחנה</w:t>'
                 '<w:footnoteReference w:id="1"/><w:t> אדם</w:t></w:r></w:p>')
        for printed, right in (("1. לא יחנה1 אדם", True), ("1. לא יחנה כל אדם", False)):
            with mock.patch("israel.docx_bylaw.plain_text", return_value=f'{BYLAW[0][1]}\n{printed}\n'):
                path = docx(BYLAW[0], extra=extra)
                if right:
                    self.assertEqual(parse(path, "1", Source("", "", "", "", "", ""))[0].body[0].number, "1.")
                else:
                    self.assertRaises(Unsupported, parse, path, "1", Source("", "", "", "", "", ""))

    def test_automatic_numbers(self):
        def p(text: str, automatic: bool) -> str:
            number = '<w:numPr><w:ilvl w:val="0"/><w:numId w:val="1"/></w:numPr>' if automatic else ""
            return f'<w:p><w:pPr><w:pStyle w:val="s5"/>{number}</w:pPr><w:r><w:t>{text}</w:t></w:r></w:p>'
        path = docx(BYLAW[0], extra=p("לא יחנה אדם.", True) + p("(ב) פטור לנכה.", False) + p("ישלם אגרה.", True))
        printed = 'חוק עזר לדוגמה (חניה), תשכ"ד1964-\n1. לא יחנה אדם.\n(ב) פטור לנכה.\n2. ישלם אגרה.\n'
        with mock.patch("israel.docx_bylaw.plain_text", return_value=printed):
            law, raw = parse(path, "1", Source("", "", "", "", "", ""))
        self.assertEqual([n.number for n in law.body], ["1.", "2."])
        self.assertEqual(verify(raw, render_body(law, municipal.LABELS, lambda r: None)), [])
        for other in (printed.replace("ישלם", "לא ישלם"), printed + "3. עוד שורה\n", printed.replace("(ב) פטור", "3. (ב) פטור")):
            with mock.patch("israel.docx_bylaw.plain_text", return_value=other), self.assertRaises(Unsupported):
                parse(path, "1", Source("", "", "", "", "", ""))

    def test_a_tracked_change_with_text_is_refused_and_an_empty_one_is_not(self):
        change = '<w:p><w:pPr><w:rPr><w:ins w:id="1"/></w:rPr></w:pPr><w:r><w:t>סוף</w:t></w:r></w:p>'
        parse(docx(*BYLAW, extra=change), "1", Source("", "", "", "", "", ""))
        change = '<w:p><w:ins w:id="1"><w:r><w:t>נוסף</w:t></w:r></w:ins></w:p>'
        with self.assertRaises(Unsupported):
            parse(docx(*BYLAW, extra=change), "1", Source("", "", "", "", "", ""))


class Mend(unittest.TestCase):
    def test_brackets_and_hyphens_in_display_order(self):
        self.assertEqual(mend(")א()1( סעיף )להלן - החוק("), "(א)(1) סעיף (להלן - החוק)")
        self.assertEqual(mend("(ב) ביום )8.6.1973("), "(ב) ביום (8.6.1973)")
        self.assertEqual(mend("סעיפים 22 ו23- לחוק"), "סעיפים 22 ו-23 לחוק")
        for right in ("(א) סעיף (1)", "א) ראשון ב) שני (כולל)", "בין 14-18 שנה", 'תשכ"ד-1964'):
            self.assertEqual(mend(right), right)


class Citations(unittest.TestCase):
    def test_only_a_known_booklet_of_that_year_is_linked(self):
        body = '## פרסומים ותיקונים\n\n- פורסם: ק"ת 2946, תשל"ג (21.12.1972), עמ\' 484\n- תיקון: ק"ת 2946, תש"ס (1.1.2000), עמ\' 4'
        first, second = gazette.link_citations(body, "פרסומים ותיקונים").split("\n")[2:]
        self.assertRegex(first, r"^- פורסם: \[ק\"ת 2946, .* 484\]\(https://free-justice\.openapi\.gov\.il/\S+\)$")
        self.assertNotIn("](", second)

    def test_text_of_the_bylaw_is_left_alone(self):
        self.assertNotIn("](", gazette.link_citations('- כאמור בק"ת 2946, תשל"ג (21.12.1972)', "פרסומים ותיקונים"))


class Same(unittest.TestCase):
    def test_file_of_another_town_or_subject(self):
        self.assertTrue(municipal.same_bylaw("חוק עזר לאילת (רוכלים), תשלד1973", 'חוק עזר לאילת (רוכלים), תשל"ד-1973', "אילת"))
        self.assertFalse(municipal.same_bylaw("חוק עזר לדיר חנא (סלילת רחובות), התשע\"ה-2015",
                                              "חוק עזר לדיר חנא (תיעול), התשע\"ה-2015", "דיר חנא"))


if __name__ == "__main__":
    unittest.main()
