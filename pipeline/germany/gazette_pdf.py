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
    for c in chars:
        small = c["size"] < 0.8 * size
        kind = "sup" if small and c["bottom"] < base - 0.8 else "sub" if small and c["bottom"] > base + 0.8 else "b" if _is_bold(c) else "text"
        text = c["text"].replace("\u00ad", "-").replace("\xa0", " ")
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
    if re.search(r"[^\W\d_]-$", left.rstrip()) and right and not AND.match(right):
        if right[0].islower():
            a[-1].text = a[-1].text[:-1]
        space = ""
    if a[-1].kind == b[0].kind:
        a[-1].text += space + b[0].text
        return a + b[1:]
    a[-1].text += space
    return a + b


def _within(char, box) -> bool:
    x, y = (char["x0"] + char["x1"]) / 2, (char["top"] + char["bottom"]) / 2
    return box[0] <= x < box[2] and box[1] <= y < box[3]


def _lines(chars: list, number: int) -> list[Line]:
    out, row = [], []
    # Characters of one line share a base line; raised ones belong to the line they overlap.
    for c in sorted(chars, key=lambda c: (round(c["bottom"], 1), c["x0"])):
        for r in reversed(row[-4:]):
            overlap = min(r["bottom"], c["bottom"]) - max(r["top"], c["top"])
            if overlap > 0.55 * min(r["bottom"] - r["top"], c["bottom"] - c["top"]):
                r["chars"].append(c)
                if c["size"] >= r["size"]:
                    r.update(top=c["top"], bottom=c["bottom"], size=c["size"])
                break
        else:
            row.append({"chars": [c], "top": c["top"], "bottom": c["bottom"], "size": c["size"]})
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


def _table(table, chars: list) -> Node | None:
    """A ruled table with its merged cells."""
    cells = [c for c in table.cells if c]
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
            for line in _lines([k for k in chars if _within(k, c)], 0):
                apart = last and line.top - last.top > 1.45 * line.size
                found = found + [Run("\n")] + line.runs if apart and found else _join(found, line.runs)
                last = line
            row.append(found)
        node.rows.append(row or [[]])
    return node if any(any(flatten(c).strip() for c in r) for r in node.rows) else None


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
        rows.append([(cs[0]["x0"], max(c["x1"] for c in cs), _runs(cs, line.size)) for cs in cells])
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


class Reader:
    def __init__(self, path: str, first: int = 1, last: int | None = None, frame: re.Pattern = FRAME):
        self.notes: list[str] = []
        self.pictures = 0
        self.items: list = []  # Line or Node(table), in the order of the page
        self.dropped: list[str] = []
        with pdfplumber.open(_upright(path)) as pdf:
            for number, page in enumerate(pdf.pages[first - 1:last], first):
                self._page(page, number, frame)
                page.close()

    def _page(self, page, number: int, frame: re.Pattern) -> None:
        tables = [t for t in page.find_tables() if len(t.rows) > 1 and max(len(r.cells) for r in t.rows) > 1]
        cells = [c for t in tables for c in t.cells if c]
        chars = [c for c in page.chars if c.get("upright", True)]
        turned = "".join(c["text"] for c in page.chars if not c.get("upright", True))
        if re.fullmatch(r"(?:www\.bundesanzeiger\.de)?BekanntmachungVeröffentlichtam\w+,[\d.]+\w+\d{4}BAnzAT[\d.]+B\d+Seite\d+von\d+(?:www\.bundesanzeiger\.de)?", re.sub(r"\s", "", turned)):
            self.dropped.append(turned)  # the head of a page whose text is printed sideways
        elif turned.strip():
            self.notes.append(f"page {number}: turned text “{turned[:60]}”")
        found: list[tuple[float, object]] = []
        for t in tables:
            node = _table(t, chars)
            if node:
                found.append((t.bbox[1], node))
        lines = _lines([c for c in chars if not any(_within(c, b) for b in cells)], number)
        kept = []
        for line in lines:
            edge = line.top < 100 or line.top > page.height - 60
            if edge and frame.match(line.text.strip()):
                self.dropped.append(line.text.strip())
            else:
                kept.append(line)
        self.pictures += sum(1 for i in page.images if i["top"] > 160 and i["width"] > 40 and i["height"] > 40)
        middle = page.width / 2
        for line in kept:
            line.centre = abs((line.x0 + line.x1) / 2 - middle) < 6 and line.x0 > 75
        found += [(line.top, line) for line in kept]
        self.items += [item for _, item in sorted(found, key=lambda f: f[0])]

    def nodes(self) -> list[Node]:
        sizes = Counter()
        for i in self.items:
            if isinstance(i, Line):
                sizes[i.size] += len(i.chars)
        main = sizes.most_common(1)[0][0]
        right = max((i.x1 for i in self.items if isinstance(i, Line)), default=0)
        out = [Node("heading")]
        stack: list[tuple[float, Node]] = []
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
            same_page = last is not None and last.page == item.page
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
            heading = item.bold and (item.centre or SECTION.match(text) or text == "Anlage")
            if heading:
                if current is out[-1] and close and last.bold and not (SECTION.match(text) and SECTION.match(flatten(out[-1].title))):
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
                last = item
                continue
            goes_on = (current is not None and current.kind == "paragraph" and last is not None and not (mark and item.x0 < last.x0 + 40 and self._starts(item, last, close))
                       and (close and not (item.centre and not last.centre and last.x1 < right - 40)
                            or not same_page and not mark and not item.centre and not re.search(r"[.:;!?]$", flatten(current.runs).strip())))
            if goes_on and close and item.bold != last.bold and last.x1 < right - 60:
                goes_on = False
            if goes_on:
                # The next word had room on the line before: the break is meant.
                word = next((c["x0"] for c in item.chars if c["text"].isspace()), item.x1) - item.x0
                meant = close and not item.centre and right - last.x1 > word + 12 and not last.text.rstrip().endswith("-")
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
        return bool(re.search(r"[:;,.]$|\b(?:und|oder)$", before)) or last.x1 < 480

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
