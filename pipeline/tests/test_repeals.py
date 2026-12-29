"""A bylaw's repeal, taken from the other row of the ministry's list."""
import sys
from pathlib import Path
from types import SimpleNamespace as NS

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from israel.municipal import _key, repeal_note, repeals  # noqa: E402


def row(name, day):
    return {"שם חוק": name, "גוף מוניציפלי": "גולן", "תאריך עדכון": day}


def law(*citations):
    return NS(history=[NS(citation=c) for c in citations])


OLD = row('חוק עוד לגולן (רוכלים), התשכ"ב-1962', "2003-01-13")
OVER = row('חוק עזר לגולן (רוכלים), תשכב1962החוק בוטל בחש"מ 852 עמוד 344 תאריך 16-06-2016 שנה עברית התשע"ו', "2016-07-28")


def note(old, over, *history):
    return repeal_note(old, repeals([old, over]).get(_key(old)), law(*history))


def test_the_other_row_says_it_was_repealed():
    assert note(OLD, OVER, "פורסם: ק\"ת 1 (1.2.1962), עמ' 3") == "הביטול פורסם בחש\"ם 852, עמ' 344 (16.6.2016)."


def test_a_note_that_contradicts_the_file_or_the_list_is_not_used():
    assert note(OLD, OVER, "חש\"ם 900 (1.1.2018), עמ' 3") is None
    assert note({**OLD, "תאריך עדכון": "2020-01-01"}, OVER) is None


def test_another_bylaw_of_the_town_is_not_touched():
    assert note(row('חוק עזר לגולן (עגלות), התשכ"ב-1962', "2003-01-13"), OVER) is None


def test_repealed_by_a_bylaw():
    by = row('חוק עזר לגולן (רוכלים), תשכב1962החוק בוטל על ידי חוק עזר לגולן (שילוט), התשע"ו-2016    נתאשר', "2016-07-28")
    assert note(OLD, by) == 'הוא בוטל על ידי חוק עזר לגולן (שילוט), התשע"ו-2016.'
