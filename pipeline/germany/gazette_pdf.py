"""The text of a digital PDF of the Bundesanzeiger or Bundesgesetzblatt as a list of Nodes. Needs pdfplumber.

What the page shows decides: a larger gap starts a paragraph, the indentation says what belongs to what, bold centred
lines are headings, ruled boxes are tables. Words divided at the end of a line are joined again.
"""
from __future__ import annotations

import io
import re
import statistics
from collections import Counter
from dataclasses import dataclass, field

import pdfplumber
import pypdfium2

from common.law_model import Node, Run, flatten

FRAME = re.compile(r"(?:www\.bundesanzeiger\.de\s*)?Bekanntmachung$|Veröffentlicht am \w+, \d|BAnz AT \d\d\.\d\d\.\d{4} [BV]\d+$|Seite \d+ von \d+$|www\.bundesanzeiger\.de|"
                   r"(?:www\.bundesanzeiger\.de\s*)?Verordnung$|Die PDF-Datei der amtlichen Veröffentlichung ist mit eine")
MARK = re.compile(r"(\(\d+[a-z]?\)|\d+(?:\.\d+)*[a-z]?\.|\d+(?:\.\d+)+|[a-z]{1,3}\)|\d+\)|[–—•·\-])\s+(?=\S)")
SECTION = re.compile(r"(?:§+\s*\d|Artikel\s\d|(?:Abschnitt|ABSCHNITT|Teil|TEIL|Kapitel|KAPITEL)\s[\dIVXA-Z]+\b|Anlage\b|Anhang\b)")
ALONE = re.compile(r"(?:§+\s*\d[\da-z]*(?:\s*(?:,|und|bis|–|-)\s*(?:§\s*)?\d+[a-z]?)*|(?:Artikel|Abschnitt|ABSCHNITT|Teil|TEIL|Kapitel|KAPITEL) [\dIVX]+[a-z]?|[IVX]+)\.?")
AND = re.compile(r"(?:und|oder|sowie|bzw\.|beziehungsweise|bis|als auch|noch)\b")


@dataclass
class Line:
    chars: list
    x0: float
    x1: float
    top: float
    size: float
    bold: bool
    page: int
    centre: bool = False
    wide_gap: bool = False
    gap: float = 0.0  # the widest gap in it, in letters
    sheet: int = 0  # the page, where "page" counts the blocks
    right: float = 0.0  # where the column ends; 0: the text of the page
    fresh: bool = False  # something new starts here, whatever stands before
    runs: list[Run] = field(default_factory=list)

    @property
    def text(self) -> str:
        return flatten(self.runs)


def _upright(path: str):
    """The file, or a copy in memory in which the pages printed sideways (wide tables) are turned."""
    turn = {}
    with pdfplumber.open(path) as pdf:
        for i, page in enumerate(pdf.pages):
            way = Counter((round(c["matrix"][0]) , round(c["matrix"][1])) if abs(c["matrix"][0]) >= 1 else (0, 1 if c["matrix"][1] > 0 else -1)
                          for c in page.chars if not c.get("upright", True))
            if way and sum(way.values()) > 0.6 * (len(page.chars) - 150):
                turn[i] = 90 if way.most_common(1)[0][0][1] > 0 else 270
            page.close()
    if not turn:
        return path
    doc = pypdfium2.PdfDocument(path)
    for i, angle in turn.items():
        doc[i].set_rotation((doc[i].get_rotation() + angle) % 360)
    out = io.BytesIO()
    doc.save(out)
    out.seek(0)
    return out


def _is_bold(char) -> bool:
    return bool(re.search(r"Bold|Bd|Heavy|Black|Halbfett|-Hv", char["fontname"].split("+")[-1]))


def _runs(chars: list, size: float) -> list[Run]:
    """The characters of a line as text, bold and raised."""
    out: list[Run] = []
    base = statistics.median(c["bottom"] for c in chars)
    before = None
    # A space that takes no room is left over from typesetting: "Über setzung".
    chars = [c for i, c in enumerate(chars) if not (c["text"].isspace() and 0 < i < len(chars) - 1 and chars[i + 1]["x0"] - chars[i - 1]["x1"] < 0.09 * size)]
    for c in chars:
        small = c["size"] < 0.8 * size
        kind = "sup" if small and c["bottom"] < base - 0.8 else "sub" if small and c["bottom"] > base + 0.8 else "b" if _is_bold(c) else "text"
        text = re.sub(r"\(cid:\d+\)", "\ufffd", c["text"]).replace("\u00ad", "-").replace("\xa0", " ")
        if before is not None and c["x0"] - before["x1"] > 0.17 * size and not before["text"].isspace() and not text.isspace():
            text = " " + text
        if text.isspace():
            kind = out[-1].kind if out else "text"
        if out and out[-1].kind == kind:
            out[-1].text += text
        else:
            out.append(Run(text, kind))
        before = c
    for r in out:
        r.text = re.sub(r"\s+", " ", r.text)
    return [r for r in out if r.text]


def _join(a: list[Run], b: list[Run], space: str = " ") -> list[Run]:
    """One line after another; a word that was divided at the end of the line is whole again."""
    if not a:
        return b
    left, right = flatten(a), flatten(b).lstrip()
    a[-1].text = a[-1].text.rstrip()
    b[0].text = b[0].text.lstrip()
    if re.search(r"[^\W\d_] ?-$", left.rstrip()) and right and not AND.match(right) and (right[0].islower() or left.rstrip()[-2] != " "):
        if right[0].islower():
            a[-1].text = a[-1].text[:-1].rstrip()
        space = ""
    if a[-1].kind == b[0].kind:
        a[-1].text += space + b[0].text
        return a + b[1:]
    a[-1].text += space
    return a + b


def _is_frame(page, table) -> bool:
    """Lines around columns or notices: they cut words, or are a few big boxes on a page with hardly any ruled line."""
    cells = [c for c in table.cells if c]
    if len(cells) > 20:
        return False
    return _cuts_words(page, table) or (len(cells) <= 9 and len(page.lines) <= 2 and any(sum(_within(k, c) for k in page.chars) > 500 for c in cells))


def _cuts_words(page, table) -> bool:
    """Whether the lines run through words: then they stand around columns or notices, and are no table's."""
    x0, top, x1, bottom = table.bbox
    chars = sorted((c for c in page.chars if c.get("upright", True) and x0 <= c["x0"] <= x1 and top <= c["top"] <= bottom), key=lambda c: (round(c["bottom"]), c["x0"]))
    cells = [c for c in table.cells if c]
    where = lambda c: next((i for i, cell in enumerate(cells) if _within(c, cell)), None)
    cut = 0
    for a, b in zip(chars, chars[1:]):
        if (a["text"].isalpha() and b["text"].isalpha() and abs(a["bottom"] - b["bottom"]) < 1 and -1 < b["x0"] - a["x1"] < 0.08 * a["size"]
                and any(a["x0"] < edge < b["x1"] for cell in cells for edge in (cell[0], cell[2])) and where(a) != where(b)):
            cut += 1
    return cut > 2


def _within(char, box) -> bool:
    x, y = (char["x0"] + char["x1"]) / 2, (char["top"] + char["bottom"]) / 2
    return box[0] <= x < box[2] and box[1] <= y < box[3]


def printed_twice(chars: list) -> set[int]:
    """Letters that stand on themselves, a hair's breadth away: that is how some PDFs print bold ("BBuunnddeess")."""
    seen, again = {}, set()
    for c in chars:
        if c["text"].isspace() or not c.get("upright", True):
            continue
        key = c["text"], c["fontname"], round(c["size"], 1)
        near = [(i, k) for i in range(-1, 2) for k in range(-1, 2)]
        x, y = int(c["x0"] // 2), int(c["top"] // 2)
        if any(abs(c["x0"] - a) < 1.2 and abs(c["top"] - b) < 1.8 for i, k in near for a, b in seen.get((key, x + i, y + k), [])):
            again.add(id(c))
        else:
            seen.setdefault((key, x, y), []).append((c["x0"], c["top"]))
    return again if len(again) > 5 else set()


def _lines(chars: list, number: int) -> list[Line]:
    out, row = [], []
    words = {}  # in a scan the words are known: each stays whole, and two that stand one above the other are not in one line
    # Characters of one line share a base line; raised ones belong to the line they overlap.
    for c in sorted(chars, key=lambda c: (round(c["bottom"], 1), c["x0"])):
        word = c.get("word")
        if word in words:
            words[word]["chars"].append(c)
            continue
        for r in reversed(row[-4:]):
            above = [min(k["x1"], c["x0"] + c["reach"]) - max(k["x0"], c["x0"]) for k in r["chars"] if k.get("word") and abs(k["bottom"] - c["bottom"]) > 0.2 * c["size"]] if word else []
            if sum(w for w in above if w > 0) > c["size"]:  # more than a dash that was read twice
                continue
            overlap = min(r["bottom"], c["bottom"]) - max(r["top"], c["top"])
            if overlap > 0.55 * min(r["bottom"] - r["top"], c["bottom"] - c["top"]):
                r["chars"].append(c)
                if c["size"] >= r["size"]:
                    r.update(top=c["top"], bottom=c["bottom"], size=c["size"])
                break
        else:
            r = {"chars": [c], "top": c["top"], "bottom": c["bottom"], "size": c["size"]}
            row.append(r)
        if word:
            words[word] = r
    for r in sorted(row, key=lambda r: r["top"]):
        cs = sorted(r["chars"], key=lambda c: c["x0"])
        inked = [c for c in cs if not c["text"].isspace()]
        if not inked:
            continue
        cs = [c for c in cs if inked[0]["x0"] - 0.1 <= c["x0"] <= inked[-1]["x1"]]
        size = Counter(round(c["size"], 1) for c in inked).most_common(1)[0][0]
        gap = max([b["x0"] - a["x1"] for a, b in zip(inked, inked[1:])] or [0])
        line = Line(cs, inked[0]["x0"], inked[-1]["x1"], r["bottom"] - size, size, sum(map(_is_bold, inked)) > 0.9 * len(inked), number, wide_gap=gap > 2.2 * size, gap=gap / size)
        line.runs = _runs(cs, size)
        out.append(line)
    return out


def _cells(table) -> list:
    """The cells of a table. Double lines give one cell twice, the smaller in the larger."""
    cells = sorted({c for c in table.cells if c})
    inside = {c: [d for d in cells if d != c and d[0] >= c[0] - 1 and d[1] >= c[1] - 1 and d[2] <= c[2] + 1 and d[3] <= c[3] + 1] for c in cells}
    cells = [c for c in cells if len(inside[c]) < 2]
    return [c for c in cells if not any(d in cells and c in inside[d] and (c not in inside or d not in inside[c] or d < c) for d in cells)]


def _table(table, chars: list) -> Node | None:
    """A ruled table with its merged cells."""
    cells = _cells(table)
    owner = {id(k): next((c for c in cells if _within(k, c)), None) for k in chars}
    xs = _edges([v for c in cells for v in (c[0], c[2])])
    ys = _edges([v for c in cells for v in (c[1], c[3])])
    node = Node("table")
    for y in range(len(ys) - 1):
        row = []
        for c in sorted(cells):
            if _near(ys, c[1]) != y:
                continue
            col, end, bottom = _near(xs, c[0]), _near(xs, c[2]), _near(ys, c[3])
            if end - col > 1 or bottom - y > 1:
                node.spans.append([len(node.rows), len(row), max(end - col, 1), max(bottom - y, 1)])
            found: list[Run] = []
            last = None
            for line in _lines([k for k in chars if owner[id(k)] == c], 0):
                apart = last and line.top - last.top > 1.45 * line.size
                found = found + [Run("\n")] + line.runs if apart and found else _join(found, line.runs)
                last = line
            row.append(found)
        node.rows.append(row or [[]])
    return node if any(any(flatten(c).strip() for c in r) for r in node.rows) else None


def _parted(node: Node, table, inner: list) -> list[tuple[float, Node]]:
    """The table in parts, each up to the row that holds an inner table."""
    ys = _edges([v for c in _cells(table) for v in (c[1], c[3])])
    cuts = sorted({next(y for y in range(1, len(ys)) if ys[y] >= u.bbox[3] - 2) for u in inner} - {len(ys) - 1})
    cuts = [y for y in cuts if not any(s[0] < y < s[0] + s[3] for s in node.spans)]
    out = []
    for a, b in zip([0, *cuts], [*cuts, len(node.rows)]):
        part = Node("table", rows=node.rows[a:b], spans=[[s[0] - a, *s[1:]] for s in node.spans if a <= s[0] < b])
        out.append((max(ys[a], table.bbox[1]), part))
    return out


def _edges(values: list[float]) -> list[float]:
    out: list[float] = []
    for v in sorted(values):
        if not out or v - out[-1] > 3:
            out.append(v)
    return out


def _near(edges: list[float], value: float) -> int:
    return min(range(len(edges)), key=lambda i: abs(edges[i] - value))


def _columns(lines: list[Line]) -> Node | None:
    """Lines that are set in columns without rules: a table, one row for each line."""
    rows, starts = [], []
    for line in lines:
        cells, cell, before = [], [], None
        for c in line.chars:
            if c["text"].isspace():
                if cell:
                    cell.append(c)
                continue
            if before is not None and c["x0"] - before["x1"] > min(1.4, max(0.8, 0.95 * line.gap)) * line.size:
                cells.append(cell)
                cell = []
            cell.append(c)
            before = c
        cells.append(cell)
        rows.append([(cs[0]["x0"], max(c["x1"] for c in cs if not c["text"].isspace()), _runs(cs, line.size)) for cs in cells])  # a space can reach into the next column
        starts += [(x0, x1) for x0, x1, _ in rows[-1]]
    # Two cells are in one column if they overlap.
    columns: list[list[float]] = []
    for x0, x1 in sorted(starts):
        if columns and x0 < columns[-1][1] - 1:
            columns[-1][1] = max(columns[-1][1], x1)
        else:
            columns.append([x0, x1])
    if len(columns) < 2:
        return None
    node = Node("table")
    for row in rows:
        out: list[list[Run]] = [[] for _ in columns]
        for x0, _, runs in row:
            i = next(i for i, c in enumerate(columns) if c[0] - 1 <= x0 <= c[1] + 1)
            out[i] = _join(out[i], runs)
        node.rows.append(out)
    return node


POST = re.compile(r"Bundesanzeiger Verlag.*Postfach.*Köln$|\bPVS[Tt]\b|Postvertriebsst")

# Frequent little words, to tell the languages of parallel columns apart.
LANGUAGES = {
    "Deutsch": "der die das und des den von im für nach zu ist wird werden oder mit dem eine einer auf durch sind als bei über nicht zur".split(),
    "Englisch": "the of and to shall by for any be with which this that or on are from such as an is".split(),
    "Französisch": "le la les des du et en dans est pour une par sur aux ou qui au dans leur être sont".split(),
    "Spanisch": "el los del las que por una se la con para en su al y o".split(),
    "Italienisch": "il di della che dei per una gli con del nel alla è delle".split(),
    "Portugiesisch": "o os da do das dos em uma para que por não ao com".split(),
}
KNOWN = {lang: frozenset(words) for lang, words in LANGUAGES.items()}


GERMAN = frozenset("bekanntmachung bekanntmachungen bgbl vom diese dieser januar februar märz april mai juni juli oktober dezember".split())


def language(text: str) -> tuple[str | None, int]:
    """The language of a stretch of text and its number of words; None if that is not certain."""
    if len(re.findall(r"[\u0370-\u1fff\u3040-\u9fff\uac00-\ud7af]", text)) > 0.5 * max(len(text.replace(" ", "")), 1):  # a German line can name a few words in another script
        return "andere Schrift", len(text.split())
    words = re.findall(r"[^\W\d_]+", text.lower())
    if len(words) < 12:
        return None, len(words)
    # Armenian in a scan that is read as Latin letters: "pwnwpwghutph". No language here has so many words without a vowel.
    long = [w for w in re.findall(r"\b[^\W\d_]{4,}\b", text) if w.islower()]
    if len(long) >= 6 and sum(not re.search("[aeiouyäöüáàâãåæèéêëìíîïòóôõøùúûýąęėįųūīāēōœ]", w) for w in long) > 0.15 * len(long) and not re.search(r"[\u0370-\u1fff]", text):
        return "andere Schrift", len(words)
    share = {lang: sum(w in known for w in words) / len(words) for lang, known in KNOWN.items()}
    best = max(share, key=share.get)
    if share[best] < 0.12:
        # "Diese Bekanntmachung ergeht im Anschluss an die Bekanntmachungen vom 5. März …": hardly a little word, but German.
        german = share["Deutsch"] + sum(w in GERMAN for w in words) / len(words)
        return ("andere Sprache" if len(words) > 40 and german < 0.05 else None), len(words)
    return best, len(words)


class Reader:
    def __init__(self, path: str, first: int = 1, last: int | None = None, frame: re.Pattern = FRAME, columns: bool = False):
        self.columns = columns
        self.zones: dict[int, tuple[str | None, int]] = {}  # with columns: number of a zone -> its language, its words
        self.before: dict[tuple[int, int], str | None] = {}
        self.foreign: Counter = Counter()  # words in other languages that were left to the original
        self.scanned = 0
        self.lists: list[int] = []  # pages whose list of names was taken for another language
        self.alone = 0  # words left to the original where no German stands on that page or next to it
        self.notes: list[str] = []
        self.pictures = 0
        self.items: list = []  # Line or Node(table), in the order of the page
        self.dropped: list[str] = []
        with pdfplumber.open(_upright(path)) as pdf:
            for number, page in enumerate(pdf.pages[first - 1:last], first):
                if again := printed_twice(page.chars):
                    self.dropped.append("".join(c["text"] for c in page.chars if id(c) in again))
                    self._page(page.filter(lambda c: id(c) not in again), number, frame)
                else:
                    self._page(page, number, frame)
                page.close()

    def _page(self, page, number: int, frame: re.Pattern) -> None:
        area = page.width * page.height
        self.scanned += any(i["width"] * i["height"] > 0.6 * area for i in page.images)
        tables = [t for t in page.find_tables() if len(t.rows) > 1 and max(len(r.cells) for r in t.rows) > 1
                  and not any((c[2] - c[0]) * (c[3] - c[1]) > 0.35 * area for c in t.cells if c)
                  # Lines around the page, its columns or two notices on it are no table.
                  and not (self.columns and re.search(r"^\s*(?:Bekanntmachung|Gesetz|Verordnung|Berichtigung)\s*$", page.crop(t.bbox, strict=False).extract_text(), re.M))
                  and not (self.columns and len([c for c in t.cells if c]) <= 4 and t.bbox[2] - t.bbox[0] > 400 and any(c[3] - c[1] > 130 for c in t.cells if c))
                  and not (self.columns and any(c[3] - c[1] > 0.28 * page.height for c in t.cells if c))
                  and not (self.columns and _is_frame(page, t))]
        cells = [c for t in tables for c in _cells(t)]
        chars = [c for c in page.chars if c.get("upright", True)]
        turned = "".join(c["text"] for c in page.chars if not c.get("upright", True))
        if re.fullmatch(r"(?:www\.bundesanzeiger\.de)?BekanntmachungVeröffentlichtam\w+,[\d.]+\w+\d{4}BAnzAT[\d.]+B\d+Seite\d+von\d+(?:www\.bundesanzeiger\.de)?", re.sub(r"\s", "", turned)):
            self.dropped.append(turned)  # the head of a page whose text is printed sideways
        elif len(turned) < 130 and frame.match(turned.strip()):
            self.dropped.append(turned)
        elif turned.strip():
            self.notes.append(f"page {number}: turned text “{turned[:60]}”")
        found: list[tuple[float, object]] = []
        for t in tables:
            # A table in a cell of this one: it stands on its own, between the rows.
            inner = [u for u in tables if u is not t and any(c[0] - 1 <= u.bbox[0] and c[1] - 1 <= u.bbox[1] and c[2] + 1 >= u.bbox[2] and c[3] + 1 >= u.bbox[3] for c in _cells(t))]
            taken = [c for u in inner for c in _cells(u)]
            node = _table(t, [k for k in chars if not any(_within(k, c) for c in taken)] if taken else chars)
            if node:
                found += _parted(node, t, inner)
        self.pictures += sum(1 for i in page.images if i["top"] > 160 and i["width"] > 40 and i["height"] > 40)
        free = [c for c in chars if not any(_within(c, b) for b in cells)]
        if self.columns:
            self._zoned(page, number, frame, free, found)
            return
        lines = _lines(free, number)
        kept = []
        for line in lines:
            edge = line.top < 100 or line.top > page.height - 60
            if edge and frame.match(line.text.strip()):
                self.dropped.append(line.text.strip())
            else:
                kept.append(line)
        middle = page.width / 2
        for line in kept:
            line.centre = abs((line.x0 + line.x1) / 2 - middle) < 6 and line.x0 > 75
        found += [(line.top, line) for line in kept]
        self.items += [item for _, item in sorted(found, key=lambda f: f[0])]

    def _extent(self, body: list[Line]) -> tuple[float, float]:
        """The left and right edge of the text of a page."""
        return min((x.x0 for x in body), default=0), max((x.x1 for x in body), default=0)

    def _gutter(self, body: list[Line], guess: float) -> float:
        """The middle of the white between two columns."""
        return guess

    def _zoned(self, page, number: int, frame: re.Pattern, chars: list, found: list) -> None:
        """A page of the Bundesgesetzblatt: bands of one, two or three columns, each column read from top to bottom."""
        body = []
        imprint = False  # who publishes and prints the gazette, and what it costs: from "Herausgeber" to its ISSN
        lines = _lines(chars, number)
        numbered = any(x.text.strip().startswith("ISSN") for x in lines)
        for line in lines:
            text = line.text.strip()
            imprint = imprint or numbered and text.startswith("Herausgeber:")
            if imprint or POST.search(text):
                self.dropped.append(text)
                imprint = imprint and not text.startswith("ISSN")
            elif (line.top < 75 or line.top > page.height - 60 or number == 1 and line.top < 275) and frame.match(text):
                self.dropped.append(text)
            else:
                body.append(line)
        if not body and not found:
            return
        left, right = self._extent(body)
        width = right - left
        # The gazette sets its text in one width; a page with only a few words says nothing about it.
        if width < 380:
            left, right = min(left, 60), max(right, page.width - 60)
            width = right - left
        layouts = [(3, [self._gutter(body, left + width / 3), self._gutter(body, left + 2 * width / 3)]), (2, [self._gutter(body, left + width / 2)])] if width > 380 else []

        def sides(line: Line, gutters: list[float]) -> set[int] | None:
            """In which columns the line has text; None if it runs across a gutter."""
            inked = [c for c in line.chars if not c["text"].isspace()]
            out = {sum((c["x0"] + c["x1"]) / 2 > g for g in gutters) for c in inked}
            for g in gutters:
                before = max((c["x1"] for c in inked if (c["x0"] + c["x1"]) / 2 <= g), default=None)
                after = min((c["x0"] for c in inked if (c["x0"] + c["x1"]) / 2 > g), default=None)
                if before is not None and after is not None and after - before < 7 or before is not None and before > g + 1 or after is not None and after < g - 1:
                    return None
            return out

        def abreast(part: list[Line], gutters: list[float]) -> bool:
            """Every column has lines, next to those of the others but not at the same height."""
            tops = [[x.top for x in part if k in sides(x, gutters)] for k in range(len(gutters) + 1)]
            if any(len(t) < 3 for t in tops):
                return False
            above, below = max(t[0] for t in tops), min(t[-1] for t in tops)
            return all(sum(above - 12 <= y <= below + 12 for y in t) >= 3 for t in tops)

        def middle(part: list[Line], gutters: list[float]) -> bool:
            """Of three columns the one in the middle begins far left of the middle of the page; the right one of two does not."""
            half = (gutters[0] + gutters[1]) / 2
            starts = [min(xs) for x in part if (xs := [c["x0"] for c in x.chars if not c["text"].isspace() and gutters[0] < (c["x0"] + c["x1"]) / 2 <= gutters[1]])]
            return sum(x < half - 8 for x in starts) >= 0.5 * len(starts)

        bands: list[tuple[int, list[float], list[Line]]] = [(1, [], body)]
        for count, gutters in layouts:
            split = []
            for n, g, lines in bands:
                if n > 1:
                    split.append((n, g, lines))
                    continue
                i, plain = 0, []
                while i < len(lines):
                    j, both = i, 0
                    while j < len(lines) and (s := sides(lines[j], gutters)) is not None:
                        both += len(s) > 1
                        j += 1
                    # "Bekanntmachung" in the middle below three columns: with it the next notice begins.
                    while count == 3 and i + 3 < j < len(lines) and sides(lines[j - 1], gutters) == {1} and lines[j - 1].top - lines[j - 2].top > 2 * lines[j - 1].size:
                        j -= 1
                    while j > i and i < len(lines) and count == 3 and sides(lines[i], gutters) == {1}:  # a centred line above
                        plain.append(lines[i])
                        i += 1
                    if (both >= 3 and both > 0.25 * (j - i) or abreast(lines[i:j], gutters)) and (count < 3 or middle(lines[i:j], gutters)):
                        if plain:
                            split.append((1, [], plain))
                            plain = []
                        split.append((count, gutters, lines[i:j]))
                        i = j
                    else:
                        plain += lines[i:max(j, i + 1)]
                        i = max(j, i + 1)
                if plain:
                    split.append((1, [], plain))
            bands = split
        for count, gutters, lines in bands:
            top = min(x.top for x in lines)
            edges = [float("-inf"), *gutters, float("inf")]
            for column in range(count):
                zone = len(self.zones) + 1
                if count == 1:
                    part, shift, wide = lines, 0.0, 0.0
                    for x in part:
                        x.centre = abs((x.x0 + x.x1) / 2 - (left + right) / 2) < 8 and x.x0 > left + 14
                else:
                    mine = [c for x in lines for c in x.chars if edges[column] <= (c["x0"] + c["x1"]) / 2 < edges[column + 1]]
                    inked = [c["x0"] for c in mine if not c["text"].isspace()]
                    if not inked:
                        continue
                    shift, wide = min(inked) - left, width / count - 6
                    part = _lines([{**c, "x0": c["x0"] - shift, "x1": c["x1"] - shift} for c in mine], number)
                    for x in part:
                        x.right = left + wide
                        x.centre = abs((x.x0 + x.x1) / 2 - (left + wide / 2)) < 6 and x.x0 > left + 8
                if count == 1:  # titles in two languages under each other: every block for itself
                    blocks = []
                    for x in part:
                        if blocks and x.top - blocks[-1][-1].top < 1.5 * max(x.size, blocks[-1][-1].size) and x.centre == blocks[-1][-1].centre and x.size == blocks[-1][-1].size:
                            blocks[-1].append(x)
                        else:
                            blocks.append([x])
                    for block in blocks:
                        zone = len(self.zones) + 1
                        self.zones[zone] = language(" ".join(x.text for x in block))
                        for x in block:
                            x.page, x.sheet = zone, number
                    found += [(x.top, x) for x in part]
                    continue
                text = " ".join(x.text for x in part)
                lang, words = language(text)
                if lang is None and count > 1:
                    lang = self.before.get((count, column))
                elif count > 1:
                    self.before[count, column] = lang
                self.zones[zone] = (lang, words)
                for x in part:
                    x.page = zone
                found += [(top + column * 0.01 + k * 0.0001, x) for k, x in enumerate(part)]
        for _, item in found:
            item.leaf = number
        self.items += [item for _, item in sorted(found, key=lambda f: f[0])]

    def only_german(self) -> None:
        """Leaves the wording in other languages to the original, if the German wording is printed too."""
        total = Counter()
        for lang, words in self.zones.values():
            total[lang] += words
        others = {lang: n for lang, n in total.items() if lang not in (None, "Deutsch")}
        if not others or total["Deutsch"] < 0.5 * max(others.values()):
            return
        # A list of names or substances is no language: only what stands beside the German wording throughout is another version.
        lists = {x for x in ("andere Sprache", "andere Schrift") if total[x] < 0.25 * total["Deutsch"]}
        text_of = lambda item: item.text if isinstance(item, Line) else flatten([r for row in item.rows for c in row for r in c])
        langs = [self.zones[item.page][0] if isinstance(item, Line) else language(text_of(item))[0] for item in self.items]
        unnamed: dict[int, list[str]] = {}
        for item, lang in zip(self.items, langs):
            if lang == "andere Sprache":
                unnamed.setdefault(item.leaf, []).extend(re.findall(r"[^\W\d_]+", text_of(item)))
        # Every language has many short words ("i", "na", "az"); a list of substances or animals has few.
        names = {leaf for leaf, words in unnamed.items() if len(words) >= 60 and sum(len(w) <= 4 and w.islower() for w in words) < 0.15 * len(words)}
        # Between such names the few words of one block do not tell its language.
        german_on = {item.leaf for item, lang in zip(self.items, langs) if lang == "Deutsch"}
        langs = ["andere Sprache" if item.leaf in names - german_on and lang else lang for item, lang in zip(self.items, langs)]
        on_leaf = Counter()
        for item, lang in zip(self.items, langs):
            on_leaf[item.leaf, lang] += len(text_of(item).split())
        # Where the versions stand one after the other, a list of names belongs to the wording before it.
        in_turn = any(others.get(x, 0) > 0.25 * total["Deutsch"] for x in ("Englisch", "Französisch"))
        kept, left_out, german, before, self.lists = [], Counter(), set(), None, []
        already = len(self.dropped)
        for item, lang in zip(self.items, langs):
            german |= {item.leaf} if lang == "Deutsch" else set()
            if lang == "Deutsch" or lang not in (None, "andere Sprache", "andere Schrift") and on_leaf[item.leaf, lang] >= on_leaf[item.leaf, "andere Sprache"]:
                before = lang  # not where a few words between names look like English
            if lang in (None, "Deutsch") or lang in lists or in_turn and lang == "andere Sprache" and item.leaf in names and before == "Deutsch":
                kept.append(item)
            else:
                text = text_of(item)
                self.dropped.append(text)
                self.foreign[lang] += len(text.split())
                left_out[item.leaf] += len(text.split())
                if lang == "andere Sprache" and item.leaf in names and item.leaf not in self.lists:
                    self.lists.append(item.leaf)
        if self.lists and total["andere Sprache"] < 0.8 * sum(total.values()) and not [x for x, n in self.foreign.items() if n > 30 and x != "andere Sprache"]:
            # Names of animals or of substances and nothing in a language that we can name: all of it stays.
            self.dropped, self.foreign, self.lists = self.dropped[:already], Counter(), []
            return
        self.items = kept
        if any(item.leaf in names and item.leaf not in self.lists for item in kept):
            self.lists = []  # the German list is there; the others are those of the other languages
        self.alone = sum(n for leaf, n in left_out.items() if not german & {leaf - 1, leaf, leaf + 1})

    def nodes(self) -> list[Node]:
        sizes = Counter()
        for i in self.items:
            if isinstance(i, Line):
                sizes[i.size] += len(i.chars)
        main = sizes.most_common(1)[0][0] if sizes else 9
        widest = max((i.x1 for i in self.items if isinstance(i, Line) and not i.right), default=0)
        out = [Node("heading")]
        stack: list[tuple[float, Node]] = []
        series: dict[tuple, tuple] = {}
        waiting: list[Node] = []  # footnotes of the page: they stand after the paragraph that runs on
        current: Node | None = None
        last: Line | None = None

        def put(node: Node, x: float) -> None:
            while stack and stack[-1][0] > x + 2.5:
                stack.pop()
            (stack[-1][1] if stack else out[-1]).children.append(node)

        def release() -> None:
            out[-1].children.extend(waiting)
            waiting.clear()

        items = list(self.items)
        i = 0
        while i < len(items):
            item = items[i]
            if isinstance(item, Node):
                previous = out[-1].children[-1] if out[-1].children else None
                out[-1].children.append(item)
                stack.clear()
                current, last = None, None
                i += 1
                continue
            # Columns without rules.
            if item.wide_gap and not item.bold and not (MARK.match(item.text) and not (i + 1 < len(items) and isinstance(items[i + 1], Line) and items[i + 1].wide_gap)):
                j = i
                while j < len(items) and isinstance(items[j], Line) and items[j].page == item.page and (
                        items[j].wide_gap or items[j].gap > 0.8 and j + 1 < len(items) and isinstance(items[j + 1], Line) and items[j + 1].wide_gap
                        and abs(items[j].x0 - items[j - 1].x0) < 2):
                    j += 1
                j = max(j, self._rows_apart(items, i))
                if j - i > 1:
                    table = _columns(items[i:j])
                    if table:
                        out[-1].children.append(table)
                        stack.clear()
                        current, last = None, None
                        i = j
                        continue
            i += 1
            text = item.text.strip()
            footnote = item.size <= 0.85 * main and not item.bold and re.match(r"\*|\d+\)?\s", text) and self._last_on_page(item, main)
            same_page = last is not None and (last.page == item.page or item.sheet > 0 and last.sheet == item.sheet)
            right = last.right if last is not None and last.right else widest
            close = same_page and item.top - last.top < 1.31 * max(item.size, last.size)
            mark = None if item.bold and item.centre else MARK.match(text)
            if footnote or waiting and waiting[-1].title and same_page and item.size <= 0.85 * main:
                if footnote:
                    waiting.append(Node("paragraph", runs=item.runs, title=[Run("open")]))
                else:
                    waiting[-1].runs = _join(waiting[-1].runs, item.runs)
                if not same_page:
                    waiting[-1].title = [Run("open")]
                last_note = item
                if last is None or not same_page:
                    last = item
                self._note_line = last_note
                continue
            heading = item.bold and (item.centre or SECTION.match(text) or text == "Anlage") or item.centre and bool(ALONE.fullmatch(text)) \
                or item.centre and item.size >= 1.2 * main \
                or item.bold and current is out[-1] and close and last.bold and not mark
            if heading:
                if current is out[-1] and close and last.bold == item.bold and not (SECTION.match(text) and SECTION.match(flatten(out[-1].title))):
                    out[-1].title = _join(out[-1].title, item.runs)
                else:
                    release()
                    if (current is out[-1] and ALONE.fullmatch(flatten(out[-1].title).strip()) and not SECTION.match(text)):
                        out[-1].title = [*out[-1].title, Run(" "), *item.runs]  # a number on a line of its own, and its title
                        last = item
                        continue
                    out.append(Node("heading", title=item.runs, level=1))
                    current = out[-1]
                    stack.clear()
                    series.clear()
                last = item
                continue
            goes_on = (current is not None and current.kind == "paragraph" and last is not None and not (mark and item.x0 < last.x0 + 40 and self._starts(item, last, close))
                       and (close and not (item.centre and not last.centre and last.x1 < right - 40)
                            or not same_page and not mark and not item.centre and not re.search(r"[.:;!?]$", flatten(current.runs).strip())))
            if item.fresh:
                goes_on = False
            if goes_on and close and item.bold != last.bold and last.x1 < right - 60:
                goes_on = False
            if goes_on:
                # The next word had room on the line before: the break is meant.
                word = next((c["x0"] for c in item.chars if c["text"].isspace()), item.x1) - item.x0
                meant = close and right - last.x1 > word + 12 and not last.text.rstrip().endswith("-") and (not item.centre or last.x1 - last.x0 < 0.5 * right)
                if meant:
                    current.runs[-1].text = current.runs[-1].text.rstrip()
                current.runs = [*current.runs, Run("\n"), *item.runs] if meant else _join(current.runs, item.runs)
                last = item
                continue
            if waiting:
                for w in waiting:
                    w.title = []
                release()
            node = Node("paragraph", runs=item.runs)
            x = item.x0
            if mark:
                node.number = mark[1]
                x = self._content_x(item, mark)
                node.runs = _cut(item.runs, mark.end() + len(item.text) - len(item.text.lstrip()))
                while stack and stack[-1][0] > x - 2.5:
                    stack.pop()
                count = re.fullmatch(r"(\(?)(\d+)([.)])", mark[1])
                if self.columns and count:  # (2) stands where (1) stood, whatever the first line is indented by
                    path = [out[-1]]
                    while path[-1].children:
                        path.append(path[-1].children[-1])
                    # Only if nothing was put behind its parent since: the order of the text stays as it is.
                    if (count[1], count[3], int(count[2]) - 1) == series.get((count[1], count[3]), (None,))[0] \
                            and all(any(n is p for p in path) for _, n in series[count[1], count[3]][1]):
                        stack[:] = series[count[1], count[3]][1]
                    series[count[1], count[3]] = (count[1], count[3], int(count[2])), list(stack)
                (stack[-1][1] if stack else out[-1]).children.append(node)
                stack.append((x, node))
            else:
                put(node, x)
            current, last = node, item
        release()
        for n in out:
            for c in n.children:
                c.title = []
        for k, n in enumerate((n for n in out if n.title), 1):
            n.anchor = f"abschnitt-{k}"
            for r in n.title:
                r.kind = "text" if r.kind == "b" else r.kind
                r.text = r.text.replace("\n", " ")
        return [n for n in out if n.title or n.children]

    @staticmethod
    def _rows_apart(items: list, i: int) -> int:
        """The end of a table without rules whose rows stand further apart: at least three, each on one line."""
        j = i + 1
        while j < len(items) and isinstance(items[j], Line) and items[j].wide_gap and items[i].sheet and items[j].sheet == items[i].sheet \
                and 1.31 * items[i].size < items[j].top - items[j - 1].top < 2 * items[i].size:
            j += 1
        after = items[j] if j < len(items) and isinstance(items[j], Line) and items[j].sheet == items[i].sheet else None
        if j - i < 3 or any(MARK.match(x.text.strip()) for x in items[i:j]) or after and 0 < after.top - items[j - 1].top < 1.31 * items[i].size:
            return i
        return j

    def _last_on_page(self, item: Line, main: float) -> bool:
        after = [i for i in self.items if isinstance(i, Line) and i.page == item.page and i.top > item.top]
        return all(i.size <= 0.85 * main for i in after)

    @staticmethod
    def _starts(item: Line, last: Line, close: bool) -> bool:
        """Whether a mark at the start of a line starts an item, or the line only happens to begin with "5." or "–"."""
        text = item.text.strip()
        if re.match(r"\d+\. (?:Januar|Februar|März|April|Mai|Juni|Juli|August|September|Oktober|November|Dezember)", text):
            return False
        if not close:
            return True
        before = last.text.rstrip()
        if text[0] in "–—-•·":
            return bool(re.search(r"[:;,.]$", before)) or item.x0 > last.x0 + 3 or MARK.match(last.text.strip()) is not None
        return bool(re.search(r"[:;,.]$|\b(?:und|oder)$", before)) or last.x1 < (last.right or 540) - 60

    @staticmethod
    def _content_x(item: Line, mark: re.Match) -> float:
        seen = 0
        want = len(re.sub(r"\s", "", mark[1]))
        for c in item.chars:
            if not c["text"].isspace():
                if seen >= want:
                    return c["x0"]
                seen += len(c["text"])
        return item.x0


def _cut(runs: list[Run], count: int) -> list[Run]:
    out = []
    for r in runs:
        take = min(count, len(r.text))
        count -= take
        if r.text[take:]:
            out.append(Run(r.text[take:], r.kind))
    if out:
        out[0].text = out[0].text.lstrip()
    return out


def wrap(nodes: list[Node]) -> list[Node]:
    """Bold and raised runs in the form of the model: the kind around, the text inside."""
    def runs(rs: list[Run]) -> list[Run]:
        apart = []
        for r in rs:  # the space after a raised number is not raised
            if r.kind in ("sup", "sub", "b") and r.text != r.text.rstrip(" "):
                apart += [Run(r.text.rstrip(" "), r.kind), Run(" ")]
            else:
                apart.append(r)
        rs = apart
        return [Run(kind=r.kind, runs=[Run(r.text)]) if r.kind in ("b", "sup", "sub") and r.text.strip() and not r.runs else r if r.kind != "b" else Run(r.text) for r in rs if r.text or r.runs]
    for n in nodes:
        n.runs, n.title = runs(n.runs), runs(n.title)
        n.rows = [[runs(c) for c in row] for row in n.rows]
        wrap(n.children)
    return nodes
