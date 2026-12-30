"""The reader of scanned pages, on pages made up here: python -m pytest pipeline/tests/test_scanned.py"""
import random
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from israel import scanned  # noqa: E402
from israel.scanned import Scan, against  # noqa: E402
from israel.treaties import Para, Run  # noqa: E402

WIDTH, HEIGHT = 1200, 1700
WORDS = "הממשלה תודיע לצד האחר על כל שינוי שחל בתקנות אלה ועל המועד שבו ייכנס השינוי לתוקף".split()
KNOWN = frozenset(WORDS) | {"הסכם", "התחייבויות", "סעיף", "חברות", "אזור", "מדינה", "תרומה", "המועצה", "פרט", "לראש"}


def line(words, right, y, left=None):
    """Words from right to left; with `left`, spread out as far as that."""
    size = [14 * len(w) for w in words]
    gap = (right - left - sum(size)) / max(1, len(words) - 1) if left is not None else 12
    out, x = [], right
    for w, wide in zip(words, size):
        out.append([w, x - wide, y, x, y + 24, 99, " ", 0])
        x -= wide + gap
    out[-1][6] = "\n"
    return out


def page(*lines):
    return {"w": WIDTH, "h": HEIGHT, "words": [w for one in lines for w in one]}


CHANCE = random.Random(7)


def column(right, left, top, rows, first=()):
    """Lines of prose; no two of them have their spaces at the same places."""
    out = []
    for i in range(rows):
        words = list(first) if i == 0 else []
        while sum(14 * len(w) + 12 for w in words) < right - left - 90:
            words.append(CHANCE.choice(WORDS))
        out.append(line(words, right, top + i * 36, left))
    return out


def text(*pages, known=KNOWN):
    scan = Scan(list(pages), known)
    return scan, "\n".join(p.text for p in scan.paragraphs(Para, known))


def test_columns_are_read_from_right_to_left():
    right, left = column(1100, 640, 200, 20, ["מדינה"]), column(560, 100, 200, 20, ["תרומה"])
    mixed = [w for pair in zip(right, left) for one in pair for w in one]  # as Vision often has them
    scan, body = text({"w": WIDTH, "h": HEIGHT, "words": mixed})
    assert body.index("מדינה") < body.index("תרומה")
    assert body[: body.index("תרומה")].count("\n") + body[: body.index("תרומה")].count(" ") > 100
    assert scan.doubts(KNOWN)["mixed"] == 0


def test_strip_of_the_facing_page_is_left_out_but_a_column_is_not():
    main = column(860, 100, 200, 20)
    cut = [line(["חברוו", "אזזר"], 1190, 200 + i * 36) for i in range(12)]
    _, body = text(page(*main, *cut))
    assert "חברוו" not in body
    whole = [line(["חברות", "אזור"], 1190, 200 + i * 36) for i in range(12)]
    _, body = text(page(*main, *whole))
    assert body.count("חברות") == 12


def test_article_number_stands_alone_also_when_the_word_is_misread():
    for word in ("סעיף", "סערף"):
        lines = [*column(1100, 100, 200, 6), line([word, "5"], 650, 450), *column(1100, 100, 500, 6)]
        _, body = text(page(*lines))
        assert "\nסעיף 5\n" in body


def test_word_cut_at_the_end_of_a_line_is_joined():
    lines = [line([*WORDS[:12], "התחייבו־"], 1100, 200, 100), line(["יות", *WORDS[4:]], 1100, 236, 100), *column(1100, 100, 272, 6)]
    lines[0][-1][6] = "-"
    scan, body = text(page(*lines))
    assert "התחייבויות" in body
    assert scan.doubts(KNOWN)["halves"] == 0


def test_short_first_page_is_kept():
    prose = [line(WORDS[i * 6: i * 6 + 6], 900, 200 + i * 36) for i in range(3)]
    title = [line(["הודפס", 'ע"י', "המדפיס", "הממשלתי"], 700, 1500), line(["המחיר", "25", "פרוטה"], 700, 1540)]
    scan, body = text(page(*prose, *title))
    assert sum(w in body for w in WORDS) == len(WORDS)
    assert "המחיר" not in body and any("המחיר" in d for d in scan.dropped)


def test_a_column_of_dates_is_not_lost_in_silence():
    names = [line([CHANCE.choice(WORDS)], 1100, 700 + i * 36) for i in range(14)]
    dates = [line([f"{i + 1}.7.24"], 640, 700 + i * 36) for i in range(14)]
    scan, _ = text(page(*column(1100, 100, 200, 10), *[w for pair in zip(names, dates) for w in pair]))
    doubts = scan.doubts(KNOWN)
    assert doubts["table"] > 8 or doubts["numbers"] > 3


def test_small_signs_and_a_number_that_was_not_read():
    words = line(["ו", "/", "או", "של", "%", "התשלייו", *WORDS[:6]], 1100, 200)
    words[0][6] = words[1][6] = ""
    words[1][5] = 45
    _, body = text(page(words, *column(1100, 100, 236, 6)))
    assert body.startswith('ו/או של [?]% התשל"ו ')


def test_gates():
    good = {"unsure": 0, "unknown": 0.03, "cuts": 10, "halves": 1, "mixed": 0, "lines": 100, "foreign": 0, "table": 1, "lost": 0, "numbers": 0, "stray": 1, "words": 900}
    ordered = "".join(f"## סעיף {n}\n\n" for n in range(1, 9))
    assert against(good, ordered) == ""
    assert "jumps" in against(good, ordered.replace("סעיף 3\n", "סעיף 8\n").replace("סעיף 6\n", "סעיף 5\n"))
    assert against({**good, "mixed": 2}, ordered) == "columns read as one"
    assert against({**good, "stray": 9}, ordered) == "letters that stand alone"
    assert against({**good, "table": 12}, ordered) == "a table"


def test_hyphen_read_as_a_quotation_mark():
    lines = [line([*WORDS[:12], 'התחייבו"'], 1100, 200, 100), line(["יות", *WORDS[4:]], 1100, 236, 100), *column(1100, 100, 272, 6)]
    assert "התחייבויות" in text(page(*lines))[1]
    known = KNOWN | {"התחייבו"}
    assert "התחייבויות" in text(page(*lines), known=known)[1]
    lines[0][0][0] = f'"{lines[0][0][0]}'  # now it closes a quotation
    assert "התחייבויות" not in text(page(*lines), known=known)[1]


def test_article_number_is_settled_by_its_neighbours():
    def heads(*names):
        items = [Para([Run(n)]) for n in names]
        for p in items:
            p.bold = True
        scanned._settle(items)
        return [scanned._text(p) for p in items]

    assert heads("סעיף 36", "סעיף 137", "סעיף 38") == ["סעיף 36", "סעיף 37", "סעיף 38"]
    assert heads("סעיף 4", "סעיף 9", "סעיף 6") == ["סעיף 4", "סעיף 9", "סעיף 6"]
    assert heads("סעיף 18", "ף 19 ס ע", "סעיף 20")[1] == "סעיף 19"


def test_a_spoilt_page_is_left_out_with_a_note(monkeypatch):
    pairs = KNOWN | {f"{a} {b}" for a in WORDS for b in WORDS}
    monkeypatch.setattr(scanned, "vocabulary", lambda: pairs)
    good = [page(*column(1100, 100, 200, 36)) for _ in range(4)]
    bad = page(*[line([*WORDS[:5], "the", "parties", "shall"], 1100, 200 + i * 36) for i in range(36)])
    pages = [good[0], good[1], bad, good[2], good[3]]

    def render(items, *_):
        return "\n\n".join(p.text for p in items)

    body = scanned.body_of(pages, Para, render, "https://example.org/a.pdf")
    assert "עמוד 3 בקובץ" in body and "parties" not in body
    with pytest.raises(scanned.Unsupported):
        scanned.body_of([good[0], bad, bad, bad], Para, render, "https://example.org/a.pdf")


def test_letters_that_stand_alone():
    assert scanned._STRAY.findall("השמירה ו/או האבטחה, סעיף (ו) או ז' העובד/ת") == []
    assert scanned._STRAY.findall("לענן ז ולעניינים ש ביעתו") == ["ז", "ש"]
