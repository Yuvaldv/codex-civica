"""gesetze-im-internet.de XML (gii-norm.dtd 1.01) -> Law. Standard library only.

Whatever the parser does not know raises Unknown: the text is then listed and not published.
What it adds to the words of the source, or leaves out, is in `labels` and `left_out`; check.py knows both.
"""
from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field

from common.law_model import Law, Node, Run, Source


class Unknown(Exception):
    pass


NAME = "Gesetze im Internet (Bundesministerium der Justiz und für Verbraucherschutz)"
SITE = "https://www.gesetze-im-internet.de"
PICTURES = "/img/germany"

# A mark for the tools of the source; it holds no words.
SILENT = {"ABWFORMAT"}
# Emphasis that is kept, and wrappers whose words are kept without it.
KEPT = {"B": "b", "I": "i", "U": "u", "SUB": "sub", "SUP": "sup"}
PLAIN = {"SP", "small", "NB", "F", "noindex", "Citation", "Revision"}
BLOCKS = {"DL", "table", "TOC", "pre"}


@dataclass
class Parsed:
    law: Law
    meta: dict
    pictures: set[str] = field(default_factory=set)
    links: set[str] = field(default_factory=set)  # anchors that stand for exactly one provision


def squeeze(text: str) -> str:
    return re.sub(r"[ \t\r\n]+", " ", text)


def plain(element: ET.Element | None) -> str:
    """The words of an element on one line."""
    if element is None:
        return ""
    parts = [element.text or ""]
    for child in element:
        parts += [" " if child.tag == "BR" else plain(child), child.tail or ""]
    return squeeze("".join(parts)).strip()


def slug(label: str) -> str:
    """'§ 14a' -> 'paragraf-14a', 'Art 1' -> 'art-1', 'Anlage 2 (zu § 3)' -> 'anlage-2-zu-paragraf-3'."""
    text = label.lower().replace("§§", " paragraf ").replace("§", " paragraf ").replace("artikel ", "art ")
    for a, b in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
        text = text.replace(a, b)
    return re.sub(r"[^a-z0-9]+", "-", text).strip("-")


class Parser:
    def __init__(self, ident: str, xml: bytes):
        self.ident = ident
        self.root = ET.fromstring(xml)
        self.pictures: set[str] = set()
        self.footnotes: dict[str, str] = {}
        for note in self.root.iter("Footnote"):
            self.footnotes[note.get("ID")] = "".join(note.get(k) or "" for k in ("Prefix", "FnZ", "Postfix")).strip()  # a space at its end would keep it from being bold

    # ─── Inline ─────────────────────────────────────────────────────────────

    def inline(self, element: ET.Element, *, cell: bool = False) -> list[Run]:
        """The runs of an element. In a cell of a table the lists become lines, as a cell holds runs only."""
        runs = [Run(squeeze(element.text or ""))]
        for child in element:
            runs += self.one(child, cell=cell)
            runs.append(Run(squeeze(child.tail or "")))
        return runs

    def one(self, e: ET.Element, *, cell: bool = False) -> list[Run]:
        tag = e.tag
        if tag == "BR":
            return [Run("\n")]
        if tag in SILENT:
            return []
        if tag in PLAIN:
            return self.inline(e, cell=cell)
        if tag == "FnArea":  # where the source prints the footnotes of a table; here they follow the provision
            return [Run("\n"), *(x for note in e for x in (*self.one(note, cell=cell), Run(" ")))]
        if tag in KEPT:
            return [Run(kind=KEPT[tag], runs=self.inline(e, cell=cell))]
        if tag == "kommentar":
            return [Run(kind="note", runs=self.inline(e))]
        if tag == "Split":
            return [Run(" ")]
        if tag == "FnR":
            label = self.footnotes.get(e.get("ID"))
            if label is None:
                raise Unknown(f"footnote {e.get('ID')} does not exist")
            return [Run(kind="sup", runs=[Run(label or "*", kind="link", section=f"fn-{slug(e.get('ID'))}")])]
        if tag == "IMG":
            name = e.get("SRC")
            self.pictures.add(name)
            return [Run("Abbildung", kind="image", url=f"{PICTURES}/{self.ident}/{name}")]
        if tag == "FILE":
            name = e.get("SRC")
            self.pictures.add(name)
            return [Run("PDF-Datei", kind="link", url=f"{PICTURES}/{self.ident}/{name}")]
        if tag == "Accolade":  # a brace drawn over several rows
            return [Run("{" if e.get("Align") == "left" else "}")]
        if tag == "QuoteL":
            return [Run("„")]
        if tag == "QuoteR":
            return [Run("“")]
        if cell and tag == "DL":
            out = []
            for number, body in self.items(e):
                out += [Run("\n"), *number, Run(" ")]
                for i, line in enumerate(body):
                    out += ([Run("\n")] if i else []) + self.inline(line, cell=True)
            return out + [Run("\n")]
        if cell and tag in ("P", "Title", "Ident"):
            return [Run("\n"), *self.inline(e, cell=True), Run("\n")]
        if cell and tag == "table":
            return [Run(kind="table", table=t) if isinstance(t, Node) and t.kind == "table" else Run("\n") for t in self.table(e)]
        if cell and tag == "FNA":
            return self.inline(e, cell=True)
        raise Unknown(f"<{tag}> inside {'a cell' if cell else 'a line'}")

    def items(self, dl: ET.Element):
        children = list(dl)
        if len(children) % 2 or any(c.tag != ("DD" if i % 2 else "DT") for i, c in enumerate(children)):
            raise Unknown("a list without pairs of number and text")
        for number, text in zip(children[::2], children[1::2]):
            if any(line.tag != "LA" for line in text):
                raise Unknown(f"<{[line.tag for line in text]}> in a list item")
            yield self.inline(number), list(text)

    # ─── Blocks ─────────────────────────────────────────────────────────────

    def blocks(self, element: ET.Element) -> list[Node]:
        """Text, lists and tables that alternate in one element, as nodes in their order."""
        out: list[Node] = []
        runs: list[Run] = [Run(squeeze(element.text or ""))]

        def close() -> None:
            nonlocal runs
            line = tidy(runs)
            if line:
                out.append(Node("paragraph", runs=line))
            runs = []

        for child in element:
            if child.tag in BLOCKS or child.tag in ("P", "LA"):
                close()
                out += self.paragraph(child) if child.tag in ("P", "LA") else self.block(child)
            elif child.tag in ("noindex", "B", "I", "U", "SP", "small", "Citation", "Revision") and any(x.tag in BLOCKS or x.tag in ("P", "LA") for x in child.iter()):
                close()
                out += self.blocks(child)
            else:
                runs += self.one(child)
            runs.append(Run(squeeze(child.tail or "")))
        close()
        return out

    def block(self, e: ET.Element) -> list[Node]:
        if e.tag == "DL":
            return [self.item(number, body) for number, body in self.items(e)]
        if e.tag == "table":
            return self.table(e)
        if e.tag == "TOC":
            return self.content(e)
        lines = tidy(self.inline(e))
        return [Node("paragraph", runs=lines)] if lines else []

    def item(self, number: list[Run], body: list[ET.Element]) -> Node:
        """A label with a picture, a lowered character or a footnote goes with the text, as `number` holds plain text only."""
        number = tidy([r for part in number for r in (part.runs if part.kind == "b" else [part])])
        simple = all(r.kind == "text" for r in number)
        nodes = [n for line in body for n in self.blocks(line)]
        node = Node("paragraph", number="".join(r.text for r in number).strip() or None if simple else None)
        if nodes and nodes[0].kind == "paragraph" and not nodes[0].number:
            first = nodes.pop(0)
            node.runs, node.children = first.runs, first.children
        if not simple:
            node.runs = [Run(kind="b", runs=number), Run(" "), *node.runs]
        node.children += nodes
        return node

    def paragraph(self, e: ET.Element) -> list[Node]:
        """One <P>. What follows its first line, such as a list and the end of the sentence, stands under it."""
        nodes = self.blocks(e)
        if not nodes or nodes[0].kind != "paragraph" or nodes[0].number or nodes[0].children:
            return nodes
        first, *rest = nodes
        m = re.match(r"\((\d+[a-z]*)\)(?=\s|$|\()", first.runs[0].text) if first.runs[0].kind == "text" else None
        if m:
            first.number = m[0]
            first.runs[0] = Run(first.runs[0].text[m.end():].lstrip())
        first.children = rest
        return [first]

    def content(self, e: ET.Element) -> list[Node]:
        if (e.text or "").strip():
            raise Unknown(f"loose text in <{e.tag}>")
        out: list[Node] = []
        name: list[Run] | None = None  # an <Ident> ("Teil 1"), which goes with the <Title> after it
        for child in e:
            if (child.tail or "").strip():
                raise Unknown(f"loose text in <{e.tag}>")
            if name is not None and child.tag != "Title":
                out += line_of(name)
                name = None
            if child.tag == "P":
                out += self.paragraph(child)
            elif child.tag == "Ident":
                name = self.inline(child)
            elif child.tag in ("Title", "Subtitle"):
                out += line_of((name + [Run(" ")] if name else []) + self.inline(child))
                name = None
            elif child.tag in BLOCKS:
                out += self.block(child)
            elif child.tag in ("kommentar", "FnArea"):
                out.append(Node("paragraph", runs=self.one(child)))
            elif child.tag not in ("BR", *SILENT):
                raise Unknown(f"<{child.tag}> in <{e.tag}>")
        return out + (line_of(name) if name else [])

    # ─── Tables ─────────────────────────────────────────────────────────────

    def table(self, e: ET.Element) -> list[Node]:
        out: list[Node] = []
        for part in e:
            if part.tag == "Title":
                out += line_of(self.inline(part))
            elif part.tag == "tgroup":
                node = self.group(part)
                if node:
                    out.append(node)
            else:
                raise Unknown(f"<{part.tag}> in a table")
        return out

    def without_spacers(self, rows: list[ET.Element]) -> list[ET.Element]:
        """Rows without any words or pictures only make room in print. One that a merged cell runs through stays."""
        out, until = [], 0
        for i, row in enumerate(rows):
            high = max((int(entry.get("morerows") or 0) for entry in row), default=0)
            if i < until or high or any(tidy(self.inline(entry, cell=True)) for entry in row):
                out.append(row)
            until = max(until, i + high + 1)
        return out

    def group(self, group: ET.Element) -> Node | None:
        columns: dict[str, int] = {}
        named: dict[str, tuple[str, str]] = {}
        width = int(group.get("cols"))
        position = 0
        parts: dict[str, list[ET.Element]] = {"thead": [], "tbody": [], "tfoot": []}
        for part in group:
            if part.tag == "colspec":
                position = int(part.get("colnum") or position + 1)
                if part.get("colname"):
                    columns[part.get("colname")] = position - 1
            elif part.tag == "spanspec":
                named[part.get("spanname")] = (part.get("namest"), part.get("nameend"))
            else:
                parts[part.tag] += part.findall("row")
        parts = {name: self.without_spacers(rows) for name, rows in parts.items()}
        rows = parts["thead"] + parts["tbody"] + parts["tfoot"]
        for i in range(1, width + 1):
            columns.setdefault(f"col{i}", i - 1)
        width = max([width, *(c + 1 for c in columns.values() if c < 200)])
        taken: set[tuple[int, int]] = set()
        node = Node("table", header_rows=len(parts["thead"]))
        for r, row in enumerate(rows):
            cells: list[list[Run]] = []
            at = 0

            def fill(until: int) -> None:
                """Places that the source gives no cell."""
                nonlocal at
                while at < until:
                    if (r, at) not in taken:
                        cells.append([])
                    at += 1

            for entry in row:
                if entry.tag != "entry":
                    raise Unknown(f"<{entry.tag}> in a row")
                while (r, at) in taken:
                    at += 1
                first, last = entry.get("namest"), entry.get("nameend")
                if entry.get("spanname") in named:
                    first, last = named[entry.get("spanname")]
                start = columns.get(first or entry.get("colname"), at)
                end = columns.get(last, start) if first and last else start
                if start < at:
                    if not first and not entry.get("colname"):
                        raise Unknown("a cell in a place that is taken")
                    start, end = at, at + end - start  # the names of the source do not fit; the order does
                fill(start)
                high = min(int(entry.get("morerows") or 0) + 1, len(rows) - r)
                place = {(r + y, x) for y in range(high) for x in range(start, end + 1)}
                if place & taken:
                    raise Unknown("merged cells that overlap")
                taken |= place
                if high > 1 or end > start:
                    node.spans.append([r, len(cells), end - start + 1, high])
                cells.append(tidy(self.inline(entry, cell=True)))
                at = end + 1
            fill(width)
            node.rows.append(cells)
        if not any(cell for row in node.rows for cell in row):
            return None
        if not node.header_rows:
            # A Markdown table must have a header. Naming the first cell a merged one of 1 × 1 has the table written as HTML.
            node.spans.append([0, 0, 1, 1]) if not any(s[:2] == [0, 0] for s in node.spans) else None
        return node

    # ─── The text ───────────────────────────────────────────────────────────

    def notes(self, holder: ET.Element) -> list[Node]:
        out = []
        for note in holder.findall("Footnotes/Footnote"):
            ident = f"fn-{slug(note.get('ID'))}"
            label = self.footnotes[note.get("ID")] or "*"
            nodes = self.blocks(note)
            first = nodes.pop(0) if nodes and nodes[0].kind == "paragraph" and not nodes[0].number else Node("paragraph")
            first.number, first.anchor, first.children = label, ident, first.children + nodes
            out.append(first)
        return out

    def remarks(self, holder: ET.Element | None) -> list[Node]:
        """The documentation office's own notes: when a provision changed, where it applies."""
        if holder is None:
            return []
        out = []
        for part in holder:
            if part.tag == "Content":
                out += self.content(part)
            elif part.tag != "Footnotes":
                raise Unknown(f"<{part.tag}> in the notes")
        out += self.notes(holder)

        def small(nodes: list[Node]) -> None:
            for n in nodes:
                n.runs = [Run(kind="note", runs=n.runs)] if n.runs else []
                small(n.children)
        small(out)
        return out

    @staticmethod
    def text_from(norm: ET.Element) -> str | None:
        """The day of "(+++ Textnachweis ab: 1.7.1998 +++)": from then on the source has the text."""
        m = re.search(r"Textnachweis ab:\s*(\d{1,2})\. ?(\d{1,2})\. ?(\d{4})", "".join(norm.itertext()))
        return f"{m[3]}-{int(m[2]):02}-{int(m[1]):02}" if m else None

    def parse(self) -> Parsed:
        norms = self.root.findall("norm")
        head = norms[0].find("metadaten")
        get = lambda tag: plain(head.find(tag)) or None  # noqa: E731
        title = get("langue")
        short, abbreviation = get("kurzue"), get("amtabk")
        inside = " - ".join(x for x in (short, abbreviation) if x)
        statements = [(s.findtext("standtyp"), plain(s.find("standkommentar"))) for s in head.findall("standangabe")]
        full = f"{title} ({inside})" if inside else title
        body: list[Node] = []
        anchors: dict[str, int] = {}
        exact: set[str] = set()

        def anchor(label: str) -> str:
            base = slug(label) or "teil"
            anchors[base] = anchors.get(base, 0) + 1
            exact.add(base) if anchors[base] == 1 else exact.discard(base)
            return base if anchors[base] == 1 else f"{base}-{anchors[base]}"

        after: list[Node] = []
        for i, norm in enumerate(norms):
            data = norm.find("metadaten")
            unit, label = data.find("gliederungseinheit"), data.findtext("enbez")
            text, notes = norm.find("textdaten/text"), norm.find("textdaten/fussnoten")
            nodes: list[Node] = []
            if text is not None:
                for part in text:
                    if part.tag in ("Content", "TOC"):
                        nodes += self.content(part)
                    elif part.tag != "Footnotes":
                        raise Unknown(f"<{part.tag}> in a text")
                nodes += self.notes(text)
            remarks = self.remarks(notes)
            if i == 0:
                body += nodes
                after = remarks
                continue
            if unit is not None and label:
                # Only says which part the provision belongs to; the official site does not show it either.
                if plain(unit.find("gliederungstitel")):
                    raise Unknown("a provision with the title of a part")
            elif unit is not None:
                number = squeeze(unit.findtext("gliederungsbez") or "").strip() or None
                level = max(1, len(unit.findtext("gliederungskennzahl") or "") // 3)
                heading = Node("heading", number=number, level=level,
                               title=one_line(self.inline(unit.find("gliederungstitel"))) if unit.find("gliederungstitel") is not None else [])
                heading.anchor = anchor(f"gliederung {unit.findtext('gliederungskennzahl')}")
                body.append(heading)
            heading_runs = one_line(self.inline(data.find("titel"))) if data.find("titel") is not None else []
            if label:
                # "(XXXX) §§ 15 bis 20": the source's mark for provisions that were dropped together.
                name = squeeze(label).replace("(XXXX)", "").strip()
                node = Node("section", number=name or None, title=heading_runs, children=nodes + remarks)
                node.anchor = anchor(name or "text")
                body.append(node)
            elif heading_runs:
                raise Unknown("a title without a provision")
            else:
                body += nodes + remarks
        empty = not body  # a title, and at most the notes of the source
        if after:
            body.append(Node("heading", title=[Run("Hinweise der Quelle")], level=1, anchor="hinweise-der-quelle", children=after))
        law = Law(
            id=self.ident, jurisdiction="germany", language="de", title=full, text_version="consolidated",
            source=Source(name=NAME, url=f"{SITE}/{self.ident}/", revision=self.root.get("builddate") or "", revised_at="",
                          licence="", licence_url=""), body=body)
        meta = {
            "title": full, "long_title": title, "short_title": short, "abbreviation": abbreviation,
            "abbreviations": list(dict.fromkeys(plain(x) for x in head.findall("jurabk"))),
            "date": get("ausfertigung-datum"), "statements": statements,
            "published_in": [f"{squeeze(f.findtext('periodikum') or '')} {squeeze(f.findtext('zitstelle') or '')}".strip() for f in head.findall("fundstelle")],
            "empty": empty,
            "text_from": self.text_from(norms[0]),
        }
        return Parsed(law, meta, self.pictures, exact)


def words(run: Run) -> str:
    return run.text + "".join(words(r) for r in run.runs)


def _blank(run: Run) -> bool:
    return run.kind != "image" and run.table is None and not words(run).strip()


def tidy(runs: list[Run]) -> list[Run]:
    """Joins neighbouring text, and drops the spaces and line breaks around the line. At most one empty line inside."""
    out: list[Run] = []
    for r in runs:
        if r.kind != "text" and not r.text and r.table is None and _blank(r):
            r = Run(words(r))
        if r.kind == "text" and not r.runs:
            if out and out[-1].kind == "text":
                out[-1] = Run(out[-1].text + r.text)
            elif r.text:
                out.append(Run(r.text))
        else:
            out.append(r)
    for r in out:
        if r.kind == "text":
            r.text = re.sub(r"\n{3,}", "\n\n", re.sub(r" *\n *", "\n", re.sub(r" {2,}", " ", r.text)))
    if out and out[0].kind == "text":
        out[0].text = out[0].text.lstrip()
    if out and out[-1].kind == "text":
        out[-1].text = out[-1].text.rstrip()
    return [r for r in out if r.kind != "text" or r.text]


def one_line(runs: list[Run]) -> list[Run]:
    out = tidy(runs)

    def flat(rs: list[Run]) -> None:
        for r in rs:
            r.text = re.sub(r"\s*\n\s*", " ", r.text)
            flat(r.runs)
    flat(out)
    return out


def line_of(runs: list[Run]) -> list[Node]:
    line = tidy(runs)
    return [Node("paragraph", runs=[Run(kind="b", runs=line)])] if line else []
