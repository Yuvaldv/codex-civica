"""python israel/tests/test_remarks.py"""
import sys
import unittest
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from common import law_model  # noqa: E402
from common.asides import plain, set_aside  # noqa: E402
from common.law_model import Law, Node, Run, Source  # noqa: E402
from israel import convert  # noqa: E402
from israel.convert import JSON_DIR  # noqa: E402
from israel.regulations import page_body  # noqa: E402
from israel.remarks import HEADING, is_remark  # noqa: E402


def note(text):
    return Run(text, "note")


def page(*nodes):
    return page_body(Law("1", "IL", "he", "חוק", "consolidated", Source("", "", "", "", "", ""), body=list(nodes)), lambda r: None)


def words_of(law):
    def runs(nodes):
        for n in nodes:
            for rs in (n.title, n.runs, *(c for row in n.rows for c in row)):
                yield (n.number or "") + plain(rs)
            yield from runs(n.children)
    return "".join(runs(law.preamble + law.body))


def letters(text):
    return Counter("".join(text.split()))


class Remarks(unittest.TestCase):
    def test_which_notes(self):
        for yes in ("[במקור: מושל המחוז]", '[צ"ל: פרק ב\']', "(מספור שגוי במקור):", "[כך נכתב במקור.]", '[צ"ל: חוק (נוסח) [משולב]]'):
            self.assertTrue(is_remark(yes), yes)
        for no in ("(בוטל).", "(החל מיום 26.1.2027):", "[על אף האמור]", "פורסם צו (ניכוי במקור)", "(ניכוי במקור)", "[א] במקור [ב]", "",
                   "(במקור לשנת 2010; מתואם – לשנת המס 2019, 81,730 ש״ח)"):
            self.assertFalse(is_remark(no), no)

    def test_the_text_reads_on_and_the_remark_is_at_the_end(self):
        body, end = page(Node("section", "2.", [Run("רישום")], anchor="section-2", children=[
            Node("paragraph", "(1)", runs=[Run("יודיע לממונה על המחוז "), note("[במקור: מושל המחוז]"), Run(", במחוז שבו הוא יושב.")]),
            Node("paragraph", "(ח)", runs=[note("[במקור לא קיים ס\"ק (ז).]"), Run(" הוגשה בקשה")]),
            Node("paragraph", runs=[Run("5 "), note("[כך מוספר במקור.]"), Run(". העלתה")]),
            Node("paragraph", runs=[note("[במקור חסר סעיף]")])])).split(f"## {HEADING}")
        self.assertIn("- **(1)** יודיע לממונה על המחוז, במחוז שבו הוא יושב.\n- **(ח)** הוגשה בקשה\n- 5\\. העלתה\n\n", body)
        self.assertIn('- [2. רישום](#section-2): "יודיע לממונה על המחוז" - במקור: מושל המחוז\n', end)
        self.assertIn('"(ח) הוגשה בקשה" - במקור לא קיים ס"ק (ז).', end)
        self.assertIn("- [2. רישום](#section-2) - במקור חסר סעיף\n", end)

    def test_a_law_has_no_such_list(self):
        law = Law("1", "IL", "he", "חוק", "consolidated", Source("", "", "", "", "", ""),
                  body=[Node("paragraph", runs=[Run("לממונה "), note("[במקור: מושל]"), Run(", ביום")])])
        self.assertEqual(convert.page_body(law, lambda r: None), "# חוק\n\n- לממונה, ביום\n")

    def test_no_word_of_the_laws_is_lost(self):
        for path in JSON_DIR.glob("*.json"):
            law = law_model.load(path)
            rest, found = set_aside(law, is_remark)
            with self.subTest(path.stem):
                notes = "".join(plain([a.note]) for a in found)
                self.assertEqual(letters(words_of(law)), letters(words_of(rest) + notes))


if __name__ == "__main__":
    unittest.main()
