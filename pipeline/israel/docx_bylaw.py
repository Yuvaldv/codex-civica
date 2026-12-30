"""Interior Ministry bylaw (.docx) -> `Law`. Stdlib, and `soffice` for automatic numbers.

The ministry's files name every paragraph's role in its Word style ("#מספר סעיף",
"#כותרתסעיף", "#רמה1"…), so the structure is read, not guessed. Anything that
would lose text (pictures, tracked changes) raises Unsupported. Automatic numbers are
not in the file's text: LibreOffice works them out, only for the files that have them.
"""
from __future__ import annotations

import re
import subprocess
import tempfile
import zipfile
from collections import Counter
from pathlib import Path
from xml.etree import ElementTree

from common.law_model import Amendment, Law, Node, Run, Source
from israel.openlaw_parser import Unsupported

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
LOSSY = ("ins", "del", "fldChar", "vanish")
PICTURES = ("drawing", "pict", "object")
PICTURE = "[תמונה, תרשים או נוסחה שבקובץ המקורי ואינם מוצגים כאן]"

SYMBOLS = {("Wingdings", "F06F"): "☐", ("Wingdings 2", "F0A3"): "☐", ("Symbol", "F0B0"): "°"}
_DP = "{http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing}docPr"
_ALTERNATE = "{http://schemas.openxmlformats.org/markup-compatibility/2006}AlternateContent"  # a drawing, given twice
_IMAGES = ("blip", "imagedata", "OLEObject")

TITLES = {"heading 1", "Normal1", "Normal2", "Normal3", "Normal4"}
_TITLE = re.compile(r"חוק עזר ל\S.*\d{4}$", re.S)  # in any style
HISTORY = {"#איזכור", "#איזכור1", "#"}
SECTION_TITLE = {"#כותרתסעיף"}
CHAPTERS = {"#-פרק": 1, "#-סימן": 1, "#-1": 1, "KoteretPerek": 1, "כותרת סימן": 2, "#כותרת סימן": 2,
            "סימן 1": 2, "#סימן 1": 2, "סימן 2": 2, "#סימן 2": 2}
LEVELS = {"#הגדרות": 1, "#רמה1": 1, "#רמה1-א": 1, "#רמה1-א-1": 1, "#רמה2": 2, "#רמה2-א": 2, "#רמה2-א-1": 2,
          "#רמה3": 3, "#רמה3-א": 3, "#רמה4": 4, "#רמה4-א": 4, "#רמה5": 5}
NOTES = {"#הערתשוליים"}

_SECTION = re.compile(r"\s*(\d+[א-ת]{0,2}\d*)\s*\.\s*")
_SUB = re.compile(r"\s*(\((?:[א-ת]{1,3}\d{0,2}|\d{1,3}[א-ת]?)\))\s*")
_NUMBER = re.compile(r"\(?(?:\d{1,3}(?:\.\d{1,3})*|[א-ת]{1,3}\d{0,2})[.)]{0,2}|[-–•·\uf0b7]|\([IVX]{1,5}\)")  # one that is generated
_AMENDED = re.compile(r"\s*\(?\s*(?:(?:תיקון|תיקונים)\b\s*:?\s*(.*?)|(ת\"ט\b.*?))\)?\s*$", re.S)
_YEAR = re.compile(r"(?<=[א-ת])(\d{4})-(?!\d)")
_TURNED = re.compile(r"(?<!\S)\)([א-ת]{1,2}\d?|\d{1,2})\((?!\S)")  # ")א(" on its own is a letter of a list
_TURNED_FIRST = re.compile(r"^(\s*(?:\([א-ת\d]{1,3}\)\s*)?)[()]([א-ת]{1,2}\d?|\d{1,2})(?<=[א-ת\d])[()](?!\S)")
_DOUBLED = re.compile(r"\(\((C6H6)(?=,)")  # a slip of one model bylaw: "בנזן ((C6H6, נפט"
_PREFIXED = re.compile(r"(?<![א-ת])([ובלמהכש]{1,3})(\d[\d.,/]*)-(?=[\s,;.)]|$)")


_NOTE, _SYMBOL = "\ue000", "\ue001"  # they stand for a reference to a note, and for a letter of a symbols font


def _balanced(marks: str) -> bool:
    depth = 0
    for c in marks:
        depth += 1 if c == "(" else -1
        if depth < 0:
            return False
    return depth == 0


def mend(text: str) -> str:
    """Files typed in old Word keep some brackets and hyphens in display order: ")1(", "תשי"ח1958-".

    Brackets are turned only if that leaves every bracket of the paragraph paired.
    """
    marks = [i for i, c in enumerate(text) if c in "()"]
    seq = "".join(text[i] for i in marks)
    if seq and not _balanced(seq):
        turned = seq.translate(str.maketrans("()", ")("))
        if not _balanced(turned):
            out, depth, i = [], 0, 0
            while i < len(seq):
                if seq[i] == ")" and depth == 0 and seq[i + 1:i + 2] == "(":
                    out += "()"
                    i += 2
                    continue
                depth += 1 if seq[i] == "(" else -1
                out.append(seq[i])
                i += 1
            turned = "".join(out)
        if _balanced(turned):
            chars = list(text)
            for i, c in zip(marks, turned):
                chars[i] = c
            text = "".join(chars)
    text = _TURNED.sub(r"(\1)", _TURNED_FIRST.sub(r"\1(\2)", _TURNED_FIRST.sub(r"\1(\2)", text)))
    text = _DOUBLED.sub(r"(\1)", text)
    text = text.replace("\uf063", "☐")  # the empty box of Webdings, in forms
    text = _YEAR.sub(r"-\1", text)
    return _PREFIXED.sub(r"\1-\2", text)


def words(text: str) -> Counter:
    return Counter(re.findall(r"[^\W\d_]+|\d+", text))


def _squeeze(text: str) -> str:
    return re.sub(r"[\s\u200e\u200f\u202a-\u202e\u00ad]", "", text)


def plain_text(path: Path) -> str:
    """The file as LibreOffice prints it, with the automatic numbers."""
    with tempfile.TemporaryDirectory() as folder:
        subprocess.run(["soffice", f"-env:UserInstallation=file://{folder}/profile", "--headless", "--convert-to",
                        "txt:Text (encoded):UTF8", "--outdir", folder, str(path)], check=True, capture_output=True, timeout=180)
        return (Path(folder) / f"{path.stem}.txt").read_text(encoding="utf-8-sig")


class _File:
    def __init__(self, path: Path):
        self.path = path
        self.labels: dict | None = None  # paragraph -> its automatic number
        with zipfile.ZipFile(path) as z:
            self.root = ElementTree.fromstring(z.read("word/document.xml"))
            names = set(z.namelist())
            self.styles, self.numbered = self._styles(z.read("word/styles.xml")) if "word/styles.xml" in names else ({}, set())
            self.notes = {kind: self._notes(z.read(f"word/{kind}s.xml"), kind)
                          for kind in ("endnote", "footnote") if f"word/{kind}s.xml" in names}
        for tag in LOSSY:
            for el in self.root.iter(W + tag):
                if el.get(W + "val") not in ("0", "false") and not self._empty(el):
                    raise Unsupported(f"<w:{tag}>")
        self._pictures()
        self.raw: list[str] = []

    def _pictures(self) -> None:
        """A mark in place of each picture; the frames, lines and logos that say nothing are removed."""
        for parent in list(self.root.iter()):
            for i, el in enumerate(list(parent)):
                inner = [el] if el.tag in [W + t for t in PICTURES] else []
                if el.tag == _ALTERNATE:
                    inner = [e for e in el.iter() if e.tag in [W + t for t in PICTURES]]
                if inner:
                    parent[i] = ElementTree.Element(W + ("space" if all(map(self._empty, inner)) else "picture"))

    def _empty(self, el) -> bool:
        """A tracked change of a paragraph mark or a space, a drawn line, or the ministry's logo: no text is lost."""
        if any((t.text or "").strip() for name in ("t", "delText") for t in el.iter(W + name)):
            return False
        if el.tag in (W + "ins", W + "del"):
            return not any(e.tag in (W + "sym", W + "drawing", W + "pict", W + "object") for e in el.iter())
        if el.tag == W + "drawing":
            names = list(el.iter(_DP))
            if names and all(d.get("title") == "wecotemp" for d in names):
                return True
        return el.tag in [W + t for t in PICTURES] and not any(e.tag.rsplit("}")[-1] in _IMAGES for e in el.iter())

    @staticmethod
    def _styles(data: bytes) -> tuple[dict[str, str], set[str]]:
        names, numbered, based = {}, set(), {}
        for s in ElementTree.fromstring(data).iter(W + "style"):
            key, name = s.get(W + "styleId"), s.find(W + "name")
            names[key] = name.get(W + "val") if name is not None else ""
            if s.find(f"{W}pPr/{W}numPr") is not None:
                numbered.add(key)
            elif (base := s.find(W + "basedOn")) is not None:
                based[key] = base.get(W + "val")
        while more := {k for k, base in based.items() if base in numbered} - numbered:
            numbered |= more
        return names, numbered

    @staticmethod
    def _notes(data: bytes, kind: str) -> dict[str, str]:
        return {n.get(W + "id"): "\n".join("".join(t.text or "" for t in p.iter(W + "t")) for p in n.iter(W + "p")).strip()
                for n in ElementTree.fromstring(data).iter(W + kind)}

    def _automatic(self, p) -> bool:
        style = p.find(f"{W}pPr/{W}pStyle")
        number = p.find(f"{W}pPr/{W}numPr/{W}numId")
        if number is not None:
            return number.get(W + "val") != "0"
        return style is not None and style.get(W + "val") in self.numbered

    def label(self, p) -> str:
        """The automatic number of a paragraph. Every paragraph must be found in LibreOffice's text, in order."""
        if self.labels is None:
            self.labels, at = {}, 0
            lines = [x for x in map(_squeeze, plain_text(self.path).split("\n")) if x]
            for q in self.root.iter(W + "p"):
                marks = {W + "br": "\n", W + "cr": "\n", W + "noBreakHyphen": "-", W + "t": "",
                         W + "footnoteReference": _NOTE, W + "endnoteReference": _NOTE, W + "sym": _SYMBOL}
                text = "".join(marks[e.tag] or e.text or "" for r in q.iter(W + "r") for e in r if e.tag in marks)
                for i, part in enumerate(x for x in map(_squeeze, text.split("\n")) if x.strip(_NOTE + _SYMBOL)):
                    # LibreOffice prints the number of a note where it is referred to.
                    end = re.compile(re.escape(part).replace(_NOTE, r"(?:\d{1,3}|[ivxl]{1,7}|\*)?")
                                     .replace(_SYMBOL, r"[^\w\s]?") + r"$")
                    if at >= len(lines) or not (m := end.search(lines[at])):
                        raise Unsupported("automatic numbering that LibreOffice reads differently")
                    before = lines[at][:m.start()]
                    if before and (i or not self._automatic(q)):
                        raise Unsupported("automatic numbering that LibreOffice reads differently")
                    if before:
                        self.labels[q] = before
                    at += 1
                if not text.strip() and self._automatic(q) and at < len(lines) and _NUMBER.fullmatch(lines[at]):
                    self.labels[q] = lines[at]  # it numbers the table that follows
                    at += 1
            if any(re.search(r"\w", x) for x in lines[at:] if not self.notes):
                raise Unsupported("automatic numbering that LibreOffice reads differently")
        return self.labels.get(p, "")

    def paragraph(self, p) -> tuple[str, list[Run]]:
        style = p.find(f"{W}pPr/{W}pStyle")
        key = style.get(W + "val") if style is not None else ""
        pieces: list[tuple[str, str]] = []  # (kind, text)
        for run in p.iter(W + "r"):
            align = run.find(f"{W}rPr/{W}vertAlign")
            kind = {"subscript": "sub", "superscript": "sup"}.get(align.get(W + "val") if align is not None else "", "text")
            if any((e := run.find(f"{W}rPr/{W}{t}")) is not None and e.get(W + "val") not in ("0", "false")
                   for t in ("strike", "dstrike")):
                kind = "struck"
            for el in run:
                if el.tag == W + "t":
                    pieces.append((kind, el.text or ""))
                elif el.tag == W + "tab":
                    pieces.append(("text", " "))
                elif el.tag in (W + "br", W + "cr"):
                    pieces.append(("text", "\n"))
                elif el.tag == W + "sym":
                    if (symbol := SYMBOLS.get((el.get(W + "font"), el.get(W + "char", "").upper()))) is None:
                        raise Unsupported(f"<w:sym> {el.get(W + 'font')} {el.get(W + 'char')}")
                    pieces.append(("text", symbol))
                elif el.tag == W + "picture":
                    pieces.append(("note", PICTURE))
                elif el.tag == W + "noBreakHyphen":
                    pieces.append(("text", "-"))
                elif el.tag in (W + "endnoteReference", W + "footnoteReference"):
                    note = self.notes.get(el.tag.removeprefix(W).removesuffix("Reference"), {}).get(el.get(W + "id"), "")
                    if note:
                        pieces.append(("note", note))
        text = "".join(t for _, t in pieces)
        if self._automatic(p) and (label := self.label(p)):
            if not _NUMBER.fullmatch(label):
                raise Unsupported("automatic numbering of another kind")
            pieces.insert(0, ("text", label + " "))
            text = label + " " + text
        self.raw.append("".join(f" {t} " if k == "note" else t for k, t in pieces))
        runs: list[Run] = []
        if any(k != "text" for k, _ in pieces):
            for kind, t in pieces:
                if kind == "note":
                    runs.append(Run(kind="note", runs=[Run(f" {t}" if t == PICTURE else f" [{mend(t)}]")]))
                elif runs and runs[-1].kind == kind:
                    runs[-1].text += t
                elif t:
                    runs.append(Run(t, kind))
            for r in runs:
                r.text = mend(r.text)
        elif text.strip():
            runs = [Run(mend(text))]
        for r in runs:
            r.text = re.sub(r"[ \t\u00a0]+", " ", r.text)
        while runs and runs[0].kind == "text" and not runs[0].text.strip():
            runs.pop(0)
        if runs:
            runs[0].text = runs[0].text.lstrip() if runs[0].kind == "text" else runs[0].text
        return self.styles.get(key, key), runs

    def table(self, tbl) -> Node:
        rows, spans, open_cells = [], [], {}
        for r, tr in enumerate(tbl.findall(W + "tr")):
            row, col = [], 0
            for tc in tr.findall(W + "tc"):
                if tc.find(f".//{W}tbl") is not None:
                    raise Unsupported("table in a table")
                grid = tc.find(f"{W}tcPr/{W}gridSpan")
                width = int(grid.get(W + "val")) if grid is not None else 1
                merge = tc.find(f"{W}tcPr/{W}vMerge")
                cell: list[Run] = []
                for p in tc.iter(W + "p"):
                    runs = self.paragraph(p)[1]
                    if runs:
                        cell += ([Run("\n")] if cell else []) + runs
                if merge is not None and merge.get(W + "val") != "restart" and col in open_cells and not cell:
                    open_cells[col][3] += 1
                else:
                    span = [r, len(row), width, 1]
                    spans.append(span)
                    open_cells.pop(col, None)
                    if merge is not None:
                        open_cells[col] = span
                    row.append(cell)
                col += width
            rows.append(row)
        return Node("table", rows=rows, spans=[s for s in spans if s[2] > 1 or s[3] > 1])


def _text(runs: list[Run]) -> str:
    return "".join(r.text for r in runs)


def _cut(runs: list[Run], length: int) -> list[Run]:
    rest = Run(runs[0].text[length:].lstrip(), runs[0].kind)
    return ([rest] if rest.text else []) + runs[1:]


def parse(path: Path, doc_id: str, source: Source) -> tuple[Law, list[str]]:
    """The law, and the raw text of its paragraphs for the check in `verify`."""
    file = _File(path)
    law = Law(id=doc_id, jurisdiction="israel", language="he", title="", text_version="consolidated", source=source)
    section: Node | None = None
    title: list[Run] = []
    amended: list[str] = []
    stack: list[tuple[int, Node]] = []
    anchors: Counter = Counter()

    def flush_title() -> None:
        """A section title no section followed: keep it as a heading of its own."""
        nonlocal title, section
        if title or amended:
            law.body.append(Node("heading", title=title, level=2, amended_by=", ".join(amended) or None))
            title, section = [], None
            amended.clear()

    def add(rank: int, runs: list[Run]) -> None:
        """A provision under the nearest one of a higher rank; "(א) (1) text" is two of them."""
        nonlocal stack
        first = True
        while True:
            m = _SUB.match(runs[0].text) if runs and runs[0].kind == "text" else None
            if not m and not first:
                break
            node = Node("paragraph", number=m[1] if m else None)
            if m:
                runs = _cut(runs, m.end())
            else:
                node.runs, runs = runs, []
            stack = [s for s in stack if s[0] < rank]
            if stack:
                stack[-1][1].children.append(node)
            elif section is not None:
                section.children.append(node)
            else:
                law.body.append(node)
            stack.append((rank, node))
            first = False
            if not (runs and runs[0].kind == "text" and _SUB.match(runs[0].text)):
                node.runs = node.runs or runs
                break
            rank += 1

    def start(runs: list[Run], number: str) -> None:
        nonlocal section, title, stack
        anchors[number] += 1
        anchor = f"section-{number}" + (f"-{anchors[number]}" if anchors[number] > 1 else "")
        section = Node("section", number=f"{number}.", title=title, anchor=anchor, amended_by=", ".join(amended) or None)
        title, stack = [], []
        amended.clear()
        law.body.append(section)
        if runs:
            add(1, runs)
            if section.children and not section.children[0].number:
                stack = []  # an opening line governs what follows, it does not contain it

    def paragraph(style: str, runs: list[Run]) -> None:
        nonlocal section, title, stack
        text = _text(runs).strip()
        plain = runs[0].kind == "text"
        number = _SECTION.match(runs[0].text) if plain else None
        if not law.title:
            named = style in TITLES or _TITLE.fullmatch(text)
            if not named or any(r.kind not in ("text", "note") and r.text.strip(" *") for r in runs):
                raise Unsupported(f"no title: {style!r}: {text[:60]}")
            law.title = re.sub(r"\s+", " ", text)
            if notes := [r for r in runs if r.kind == "note"]:
                law.preamble.append(Node("paragraph", runs=notes))
        elif style in HISTORY and not law.body:
            whole = "".join(r.text + _text(r.runs or []) for r in runs)
            law.history.append(Amendment(re.sub(r"\s+", " ", whole).strip()))
        elif style in HISTORY or style in NOTES:
            flush_title()
            law.body.append(Node("paragraph", runs=[Run(kind="note", runs=runs)]))
            section, stack = None, []
        elif style.startswith("#תיקונים") and (m := _AMENDED.match(text)) and all(r.kind == "text" for r in runs):
            amended.append(re.sub(r"\s+", " ", m[1] or m[2] or "").strip() or text)
        elif number and (style in ("#מספר סעיף", "#תיקונים") or style in SECTION_TITLE or style in CHAPTERS):
            start(_cut(runs, number.end()), number[1])
        elif style in SECTION_TITLE or style.startswith("#תיקונים") and not number:
            if title:
                title.append(Run(" "))
            title.extend(runs)
        elif style in ("#מספר סעיף",):
            if title:
                law.body.append(Node("section", title=title, amended_by=", ".join(amended) or None))
                section, title, stack = law.body[-1], [], []
                amended.clear()
            add(1, runs)
        elif style in CHAPTERS:
            flush_title()
            law.body.append(Node("heading", title=runs, level=CHAPTERS[style]))
            section, stack = None, []
        elif style in LEVELS:
            if title:
                law.body.append(Node("section", title=title, amended_by=", ".join(amended) or None))
                section, title, stack = law.body[-1], [], []
                amended.clear()
            add(LEVELS[style], runs)
        else:  # enactment words, dates, signatures, free text
            flush_title()
            node = Node("paragraph", runs=runs)
            (law.body if law.body else law.preamble).append(node)
            section, stack = None, []

    body = file.root.find(W + "body")

    def blocks(parent):
        for el in parent:
            if el.tag in (W + "p", W + "tbl"):
                yield el
            elif el.tag in (W + "sdt", W + "sdtContent", W + "customXml", W + "smartTag"):
                yield from blocks(el)
            elif el.tag not in (W + "sectPr", W + "bookmarkStart", W + "bookmarkEnd", W + "proofErr", W + "sdtPr",
                                W + "permStart", W + "permEnd"):
                raise Unsupported(f"block {el.tag.removeprefix(W)}")

    for el in blocks(body):
        if el.tag == W + "tbl":
            table = file.table(el)
            if any(cell for row in table.rows for cell in row):
                flush_title()
                law.body.append(table)
                section, stack = None, []
        else:
            style, runs = file.paragraph(el)
            if runs:
                paragraph(style, runs)
    flush_title()
    law.body = number_titles(law.body)
    if not law.title:
        raise Unsupported("empty file")
    if not any(n.kind == "section" for n in law.body) and not law.preamble and len(law.body) < 1:
        raise Unsupported("no text after the title")
    return law, file.raw


_PART = re.compile(r"\s*(?:ה?תוספת|טופס|חלק|פרק|סימן|נספח|לוח)\b")


def number_titles(body: list[Node]) -> list[Node]:
    """A title that stands alone, and after it "7. text" in a style that names no section: together they are section 7.

    Only where 7 comes after section 6, so that the items of a schedule and of a form stay as they are."""
    out: list[Node] = []
    last, taking = 0, False
    for n in body:
        before = out[-1] if out else None
        titled = n if n.kind == "section" and not n.number and n.title else \
            before if n.kind == "paragraph" and before is not None and before.kind == "heading" else None
        opening = n.children[0] if titled is n and n.children else n
        first = opening.runs[0] if titled and opening.kind == "paragraph" and not opening.number and opening.runs else None
        m = _SECTION.match(first.text) if first and first.kind == "text" else None
        if m and m[1] == str(last + 1) and not _PART.match(_text(titled.title)):
            rest = _cut(opening.runs, m.end())
            inner = []
            while rest and rest[0].kind == "text" and (sub := _SUB.match(rest[0].text)):
                rest = _cut(rest, sub.end())
                inner.append(Node("paragraph", number=sub[1]))
            inner = inner or [Node("paragraph")]
            inner[-1].runs = rest
            inner[-1].children = opening.children
            for above, below in zip(inner, inner[1:]):
                above.children.append(below)
            section = Node("section", number=f"{m[1]}.", title=titled.title, anchor=f"section-{m[1]}", amended_by=titled.amended_by,
                           children=inner[:1] + (n.children[1:] if titled is n else []))
            if titled is not n:
                out.pop()
            out.append(section)
            last, taking = last + 1, titled is not n
            continue
        if n.kind == "section" and n.number and (number := re.match(r"\d+", n.number)):
            last = int(number[0])
        elif n.kind == "heading" and _PART.match(_text(n.title)) and not re.match(r"\s*(?:פרק|סימן|חלק)", _text(n.title)):
            last = -1  # a schedule: its items are no sections
        if n.kind == "paragraph" and taking and n.number:
            out[-1].children.append(n)
            continue
        taking = False
        out.append(n)
    seen: set[str] = set()
    for n in out:
        if n.kind == "section" and n.anchor:
            base, k = re.sub(r"-\d+$", "", n.anchor) if n.anchor.count("-") > 1 else n.anchor, 1
            while n.anchor in seen:
                k += 1
                n.anchor = f"{base}-{k}"
            seen.add(n.anchor)
    return out


def verify(raw: list[str], markdown: str) -> list[str]:
    """Every word of the file is on the page, and no other."""
    page = re.sub(r"^(#+ .*?)? ?<span id=\"[^\"]*\" />", r"\1", markdown, flags=re.M)
    page = re.sub(r"<br/>", "\n", page)
    page = re.sub(r"</?(?:small|del|sub|sup|table|thead|tbody|tr|t[dh])(?: \w+=\"\d+\")*>", lambda m: "" if m[0][1:4] in ("sub", "sup") or m[0][2:5] in ("sub", "sup") else " ", page)
    page = re.sub(r"^## פרסומים ותיקונים$|^> תיקונים:", "", page, flags=re.M)
    page = re.sub(r"\\(.)", r"\1", page).replace("&amp;", "&")
    want, got = words("\n".join(raw)), words(page)
    # The label "תיקון:" of a marginal note becomes the page's own label.
    dropped = {w: n for w, n in (want - got).items() if w not in ("תיקון", "תיקונים")}
    added = got - want
    return ([f"missing words: {dict(list(dropped.items())[:6])}"] if dropped else []) + \
           ([f"added words: {dict(list(added.items())[:6])}"] if added else [])
