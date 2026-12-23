#!/usr/bin/env python3
"""Offline tests: python pipeline/israel/tests/test_municipal.py  (stdlib only)"""
from __future__ import annotations

import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from common.law_markdown import render_body  # noqa: E402
from common.law_model import Source  # noqa: E402
from israel import municipal  # noqa: E402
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

    def test_the_check_sees_a_lost_and_an_added_word(self):
        law, raw = parse(docx(*BYLAW), "1", Source("", "", "", "", "", ""))
        page = render_body(law, municipal.LABELS, lambda r: None)
        self.assertTrue(verify(raw, page.replace("לנכה", "")))
        self.assertTrue(verify(raw, page + "מילה"))

    def test_what_would_lose_text_is_refused(self):
        with self.assertRaises(Unsupported):
            parse(docx(*BYLAW, extra="<w:p><w:r><w:drawing/></w:r></w:p>"), "1", Source("", "", "", "", "", ""))
        numbered = '<w:p><w:pPr><w:numPr><w:numId w:val="3"/></w:numPr></w:pPr><w:r><w:t>טקסט</w:t></w:r></w:p>'
        with self.assertRaises(Unsupported):
            parse(docx(*BYLAW, extra=numbered), "1", Source("", "", "", "", "", ""))


class Mend(unittest.TestCase):
    def test_brackets_and_hyphens_in_display_order(self):
        self.assertEqual(mend(")א()1( סעיף )להלן - החוק("), "(א)(1) סעיף (להלן - החוק)")
        self.assertEqual(mend("(ב) ביום )8.6.1973("), "(ב) ביום (8.6.1973)")
        self.assertEqual(mend("סעיפים 22 ו23- לחוק"), "סעיפים 22 ו-23 לחוק")
        for right in ("(א) סעיף (1)", "א) ראשון ב) שני (כולל)", "בין 14-18 שנה", 'תשכ"ד-1964'):
            self.assertEqual(mend(right), right)


class Same(unittest.TestCase):
    def test_file_of_another_town_or_subject(self):
        self.assertTrue(municipal.same_bylaw("חוק עזר לאילת (רוכלים), תשלד1973", 'חוק עזר לאילת (רוכלים), תשל"ד-1973', "אילת"))
        self.assertFalse(municipal.same_bylaw("חוק עזר לדיר חנא (סלילת רחובות), התשע\"ה-2015",
                                              "חוק עזר לדיר חנא (תיעול), התשע\"ה-2015", "דיר חנא"))


if __name__ == "__main__":
    unittest.main()
