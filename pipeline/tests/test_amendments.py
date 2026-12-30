"""What an amending file puts in and takes out, and whether the law has it."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from israel.amendments import changes, judge, norm, threes, words  # noqa: E402

NAMES = {"1": "חוק הגז", "2": "חוק הדואר"}


def block(text, section=None, title="", centred=False):
    return {"page": 1, "text": text, "section": section, "title": title, "centred": centred}


FILE = [
    block('חוק הגז (תיקון), התש"ף-2020', centred=True),
    block('בסעיף 5(א) לחוק העיקרי, במקום "מנהל" יבוא "ממונה על הבטיחות במשרד".', "1"),
    block('בחוק הדואר, התשמ"ו-1986, בסעיף 7, המילים "או מברק דחוף" – יימחקו.', "2"),
    block("אחרי סעיף 9 לחוק העיקרי יבוא:", "3"),
    block('"9א. הוראה חדשה לגמרי."'),
]


def law(section, text):
    return {"threes": set(threes(words(text))), "sections": {section: {"years": set(), "start": text[:60], "text": norm(text)}}}


def test_each_change_goes_to_its_law_and_section():
    got = [(c["law"], c["section"], c.get("new") or c.get("old")) for c in changes(FILE, NAMES)]
    assert got[:2] == [("1", "5", "ממונה על הבטיחות במשרד"), ("2", "7", "או מברק דחוף")]
    assert got[2][0] == "1" and "הוראה חדשה לגמרי" in got[2][2]


def test_a_change_that_was_left_out_is_found_and_one_that_was_made_is_not():
    put, out, _ = changes(FILE, NAMES)
    assert judge(put, law("5", "מנהל רשאי להורות על בדיקה"), False, lambda t: False) == "inserted"
    assert judge(put, law("5", "ממונה על הבטיחות במשרד רשאי להורות"), False, lambda t: False) is None
    assert judge(put, law("5", "מנהל רשאי להורות על בדיקה"), True, lambda t: False) == "old words"
    assert judge(out, law("7", "מכתב או מברק דחוף יימסר"), False, lambda t: False) == "deleted"
    assert judge(out, law("7", "מכתב יימסר"), False, lambda t: False) is None
