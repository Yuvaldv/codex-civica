"""Reads a digital Hebrew PDF: lines in reading order, tables and footnotes. Needs pdfplumber.

A PDF only says where each character stands. A Hebrew line runs from right to left, except for the
numbers and Latin words in it, so the order of reading is worked out here. `extension_orders.py`
checks the result against another program that reads PDF files.
"""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from statistics import median

import pdfplumber
from pdfminer.pdffont import PDFCIDFont, PDFSimpleFont

SUP = "\ue000"  # stands for one superscript, whose text is kept beside the line
GAP = "\ue001"  # a wide empty stretch: the next column of a table
# What runs from left to right inside a Hebrew line, as the bidirectional algorithm has it.
_LTR = re.compile(r"\d*[A-Za-z](?:[^\u0590-\u05ff()\ue000]*[A-Za-z0-9])?|[%₪$€#°]*\d+(?:[.,:/+-]\d+)*[%₪$€#°]*")


class Unsupported(ValueError):
    """The layout holds something this reader does not know, so the order is not converted."""


# Some files name a glyph wrongly: a dot is called a space, or 3 is called 2, so the text layer loses
# what the page shows. The same glyph of the same font is named correctly in the other files, and
# those names are used in all of them. Parentheses are named as they are read, not as they look.
_DAVID = {**{19 + n: str(n) for n in range(10)}, 40: ")", 41: "("}
_GLYPHS = {
    "HadasaMFOMedium": {15: ".", 10: ")", 11: "(", 60: "]", 62: "["},
    "HadasaMFOBold": {10: ")", 11: "("},
    "David": {**_DAVID, 11: ")", 12: "("},
    "Times New Roman": {19 + n: str(n) for n in range(10)},
    "David-Bold": {40: ")", 41: "(", 12: ")", 13: "("},
}


def _named(original):
    def to_unichr(font, cid):
        family = str(font.fontname).split("+")[-1]
        known = _GLYPHS.get(family, {}).get(cid)
        return known if known and (cid >= 40 or isinstance(font, PDFCIDFont)) else original(font, cid)
    return to_unichr


PDFCIDFont.to_unichr = _named(PDFCIDFont.to_unichr)
PDFSimpleFont.to_unichr = _named(PDFSimpleFont.to_unichr)


def logical(visual: str) -> str:
    """A line as it looks from left to right -> as it is read."""
    parts, at = [], 0
    for m in _LTR.finditer(visual):
        parts += [visual[at:m.start()][::-1], m[0]]
        at = m.end()
    parts.append(visual[at:][::-1])
    return "".join(reversed(parts))


@dataclass
class Line:
    page: int
    top: float
    bottom: float
    x0: float
    x1: float
    size: float
    bold: bool
    font: str
    visual: str  # from left to right, as drawn
    sups: list[str] = field(default_factory=list)  # in reading order
    first_word: float = 0  # its width
    gaps: int = 0  # wide empty stretches inside the line
    left: float = 0  # the column the line stands in
    right: float = 0
    note: bool = False


@dataclass
class Table:
    page: int
    top: float
    bottom: float
    x0: float
    x1: float
    rows: list[list[list[Line]]]  # the first cell is the one on the right
    spans: list[list[int]]


def lines_of(chars: list[dict], page: int, body: float) -> list[Line]:
    """The characters of one column or cell as lines, from top to bottom."""
    rows: list[list[dict]] = []
    ink = [c for c in chars if c["text"].strip()]
    for c in sorted((c for c in ink if c["size"] >= body * 0.8), key=lambda c: c["bottom"]):
        if rows and c["bottom"] - rows[-1][0]["bottom"] < c["size"] * 0.35:
            rows[-1].append(c)
        else:
            rows.append([c])
    loose: list[list[dict]] = []
    for c in sorted((c for c in ink if c["size"] < body * 0.8), key=lambda c: c["bottom"]):
        # A small raised character belongs to the line it touches.
        middle = (c["top"] + c["bottom"]) / 2
        near = [r for r in rows if r[0]["top"] - r[0]["size"] * 0.4 < middle < r[0]["bottom"]]
        if near:
            near[-1].append(c)
        elif loose and c["bottom"] - loose[-1][0]["bottom"] < 2.5:
            loose[-1].append(c)
        else:
            loose.append([c])
    blanks = [c for c in chars if not c["text"].strip()]
    out = []
    for row in rows + loose:
        top, bottom = min(c["top"] for c in row), max(c["bottom"] for c in row)
        out.append(_line(row + [c for c in blanks if top <= (c["top"] + c["bottom"]) / 2 <= bottom], page))
    return sorted(out, key=lambda x: x.top)


_POINT = re.compile("[\u0591-\u05bd\u05bf\u05c1\u05c2\u05c4-\u05c7]")


def _under_ink(blank: dict, ink: list[dict]) -> bool:
    """A space left over from editing lies under letters that touch each other: nothing is seen there."""
    left = max((c["x1"] for c in ink if c["x0"] <= blank["x0"]), default=None)
    right = min((c["x0"] for c in ink if c["x0"] > blank["x0"]), default=None)
    return left is not None and right is not None and right - left < blank["size"] * 0.06


def _line(row: list[dict], page: int) -> Line:
    points = [c for c in row if _POINT.match(c["text"])]
    row = sorted((c for c in row if c not in points), key=lambda c: (c["x0"], c["x1"]))
    for p in points:  # vowel points stand on their letter, wherever the file has them
        letters = [c for c in row if c["text"].strip()]
        on = min(letters, key=lambda c: abs(c["x0"] + c["x1"] - p["x0"] - p["x1"]))
        if not "א" <= on["text"] <= "ת":
            continue
        row[row.index(on)] = {**on, "text": p["text"] + on["text"]}
    ink = [c for c in row if c["text"].strip()]
    row = [c for c in row if c["text"].strip() or not _under_ink(c, ink)]
    size = Counter(round(c["size"], 1) for c in ink).most_common(1)[0][0]
    visual, sups, last, gaps = "", [], None, 0
    foot = max(c["bottom"] for c in ink)
    # A line that has its spaces as characters needs no guessing; letters may stand apart in it.
    space = 0.4 if (len(row) - len(ink)) * 12 > len(ink) else 0.16
    between = [b["x0"] - a["x1"] for a, b in zip(ink, ink[1:])]
    if len(between) > 4 and median(between) > size * 0.12:  # set with wide spaces between the letters
        space = median(between) / size + 0.16
    for c in row:
        if not c["text"].strip():
            visual += "" if visual.endswith(" ") else " "
            continue
        gap = c["x0"] - last["x1"] if last else 0
        if gap > size * 2.5:
            gaps += 1
            visual = visual.rstrip() + GAP
        raised = c["size"] < size * 0.8 and c["bottom"] < foot - size * 0.1
        if gap > size * (0.4 if raised and visual.endswith(SUP) else space) and not visual.endswith((" ", GAP)):
            visual += " "
        if raised:
            if visual.endswith(SUP):
                sups[-1] += c["text"]
            else:
                visual += SUP
                sups.append(c["text"])
        else:
            visual += c["text"]
        last = c
    start = right = max(c["x1"] for c in ink)
    for c in sorted(ink, key=lambda c: -c["x1"]):
        if start - c["x1"] > size * 0.16:
            break
        start = min(start, c["x0"])
    return Line(page, min(c["top"] for c in ink), max(c["bottom"] for c in ink), min(c["x0"] for c in ink), right, size,
                sum("Bold" in c["fontname"] for c in ink) > len(ink) / 2,
                Counter(c["fontname"] for c in ink).most_common(1)[0][0].split("+")[-1], re.sub(" +", " ", visual).strip(), sups[::-1],
                right - start, gaps)


def _marks(values: list[float]) -> list[float]:
    out: list[float] = []
    for v in sorted(values):
        if not out or v - out[-1] > 2.5:
            out.append(v)
    return out


def _drawn(o: dict) -> bool:
    """Word fills white boxes behind the text; they are not the lines of a table."""
    color = o.get("non_stroking_color")
    return not (o["object_type"] == "rect" and o["fill"] and not o["stroke"]
                and all(v == 1 for v in (color if isinstance(color, (tuple, list)) else (color,))))


def tables_of(page, number: int, body: float, chars: list[dict]) -> list[Table]:
    out = []
    for t in page.filter(_drawn).find_tables():
        xs, ys = _marks([x for c in t.cells for x in (c[0], c[2])]), _marks([y for c in t.cells for y in (c[1], c[3])])
        if len(xs) < 3 or len(ys) < 2:
            continue
        near = lambda marks, v: min(range(len(marks)), key=lambda i: abs(marks[i] - v))  # noqa: E731
        rows: list[list] = [[] for _ in ys[1:]]
        covered = 0
        for x0, top, x1, bottom in t.cells:
            a, b, r, s = near(xs, x0), near(xs, x1), near(ys, top), near(ys, bottom)
            covered += (b - a) * (s - r)
            inside = [c for c in chars if x0 <= (c["x0"] + c["x1"]) / 2 < x1 and top <= (c["top"] + c["bottom"]) / 2 < bottom]
            rows[r].append((-b, b - a, s - r, lines_of(inside, number, body)))
        if covered != (len(xs) - 1) * (len(ys) - 1):
            raise Unsupported(f"page {number}: a table with uneven cells")
        spans, cells = [], []
        for r, row in enumerate(rows):
            row.sort(key=lambda c: c[0])
            spans += [[r, i, cols, high] for i, (_, cols, high, _) in enumerate(row) if cols > 1 or high > 1]
            cells.append([c[3] for c in row])
        x0, top, x1, bottom = t.bbox
        if any(line for row in cells for line in row):
            out.append(Table(number, top, bottom, x0, x1, cells, spans))
    return out


def read(path, columns: bool) -> list[list]:
    """The lines and tables of each page, in reading order."""
    with pdfplumber.open(path) as pdf:
        sizes = Counter(round(c["size"], 1) for p in pdf.pages for c in p.chars if c["text"].strip())
        body = sizes.most_common(1)[0][0]
        pages = [(p, [_repaired(c) for c in p.chars]) for p in pdf.pages]
        return [_page(p, chars, body, columns) for p, chars in pages]


def _repaired(c: dict) -> dict:
    if "(cid:" in c["text"]:
        raise Unsupported("characters without text")
    if c["text"] == "\uf0b7":  # the bullet of the Symbol font
        return {**c, "text": "•"}
    if c["text"] == "\uf061" and "Symbol" in c["fontname"]:
        return {**c, "text": "α"}
    if c["text"] == "\uf02d":
        return {**c, "text": "-"}
    if "\uf020" <= c["text"] <= "\uf0fa" and "Symbol" not in c["fontname"] and "dings" not in c["fontname"]:
        return {**c, "text": old_hebrew(c["text"])}
    return c


def old_hebrew(text: str) -> str:
    """Old Hebrew fonts keep their letters at F0E0 to F0FA, and the common signs at F020 to F07E."""
    return re.sub("[\uf020-\uf07e\uf0e0-\uf0fa]", lambda m: chr(ord(m[0]) - 0xF000 + (0x4F0 if m[0] >= "\uf0e0" else 0)), text)


def _page(page, chars: list[dict], body: float, columns: bool) -> list:
    number = page.page_number
    tables = tables_of(page, number, body, chars)
    free = [c for c in chars if not any(t.x0 <= (c["x0"] + c["x1"]) / 2 <= t.x1 and
                                        t.top <= (c["top"] + c["bottom"]) / 2 <= t.bottom for t in tables)]
    lines = [x for x in lines_of(free, number, body) if not _furniture(x, page.height)]
    if not lines:
        return tables
    left, right, middle = min(x.x0 for x in lines), max(x.x1 for x in lines), page.width / 2
    zones: list[tuple[str, list]] = []
    for x in sorted(lines + tables, key=lambda x: x.top):
        crosses = isinstance(x, Table) or any(c["x0"] < middle + 3 and c["x1"] > middle - 3 and c["text"].strip()
                                              and x.top - 0.5 <= c["top"] and c["bottom"] <= x.bottom + 0.5 for c in free)
        kind = "wide" if crosses or not columns else "side"
        if zones and zones[-1][0] == kind:
            zones[-1][1].append(x)
        else:
            zones.append((kind, [x]))
    # Short lines on one side only are not a column: they belong with the text around them.
    joined: list[tuple[str, list]] = []
    for kind, zone in zones:
        if kind == "side" and not _two_columns(zone, left, right, middle):
            kind = "wide"
        if joined and joined[-1][0] == kind == "wide":
            joined[-1][1].extend(zone)
        else:
            joined.append((kind, list(zone)))
    zones = joined
    rules = [r for r in page.lines + [r for r in page.rects if _drawn(r)] if r["height"] < 1.5 and 30 < r["width"] < 200]
    items = []
    for kind, zone in zones:
        parts = [(zone, left, right)]
        if kind == "side":
            top, bottom = min(x.top for x in zone) - 0.5, max(x.bottom for x in zone) + 0.5
            inside = [c for c in free if top <= c["top"] and c["bottom"] <= bottom]
            parts = [(lines_of([c for c in inside if c["x0"] > middle], number, body), middle, right),
                     (lines_of([c for c in inside if c["x0"] <= middle], number, body), left, middle)]
        for part, a, b in parts:
            edge = max(x.x1 for x in part)
            for x in part:
                if isinstance(x, Line):
                    x.left, x.right = min(y.x0 for y in part) if kind == "side" else a, edge if kind == "side" else b
            _mark_notes(part, [r["top"] for r in rules if a - 5 <= r["x0"] and r["x1"] <= b + 5])
            items += part
    return items


def _two_columns(zone: list[Line], left: float, right: float, middle: float) -> bool:
    """Text set in two columns fills both of them; a table or a signature does not."""
    full = lambda a, b: sum(x.x0 < a + 8 and x.x1 > b - 20 for x in zone)  # noqa: E731
    lines = [x for x in zone if x.x0 < middle < x.x1]  # both columns, on one baseline
    return full(left, right) >= 3 or (full(left, middle - 6) >= 3 and full(middle + 6, right) >= 3) or len(lines) > 8


_NOTE = re.compile(r"\s*(?:[\ue000*]|[\[\]]\d+[\[\]]|\d{1,3}\s)")


def _mark_notes(lines: list, rules: list[float]) -> None:
    """Footnotes stand below a short rule, and each opens with its number."""
    for rule in rules:
        if any(-1 < rule - x.bottom < 3 or x.top < rule < x.bottom for x in lines):
            continue  # it underlines a heading
        below = [x for x in lines if x.top > rule - 1]
        if not below or not isinstance(below[0], Line) or not _NOTE.match(logical(below[0].visual)) \
                and not _NOTE.match(logical(below[0].visual)):
            continue
        for x in below:
            if isinstance(x, Table) or x.bold or x.size > below[0].size + 1:
                break
            x.note = True


def _furniture(line: Line, height: float) -> bool:
    """Page numbers, and the name of the gazette at the foot of its pages."""
    if 60 < line.top < height - 60:
        return False
    text = logical(line.visual)
    return bool(re.fullmatch(r"[-– ]*\d{1,3}[-– ]*", text) or re.search(r"ילקוט הפרסומים \d", text)
                or re.match(r"המחיר \d+ אגורות|\d\d/\d\d/\d\d.\d\d:\d\d$", text) or "DoCenter" in text)
