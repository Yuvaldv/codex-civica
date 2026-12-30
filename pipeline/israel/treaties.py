#!/usr/bin/env python3
"""International treaties (כתבי אמנה) -> treaties/israel/<number>.md

    python pipeline/israel/treaties.py --fetch     # download, then convert
    python pipeline/israel/treaties.py             # convert what was downloaded

The collection is the Ministry of Justice's, on gov.il. The official files hold the treaty in Hebrew and
in English side by side; the page has the Hebrew text as it is, and links to the file. Most files are scans:
their text comes from Google Vision (`scan.py`, `scanned.py`) and the page says so; where something speaks against
what was read, there is a link and no text. Subject, party and dates come from the collection's own index.
Needs pdfplumber, poppler and LibreOffice (for the files in the old .doc format).
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import tempfile
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from collections import Counter
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from dataclasses import dataclass, field
from functools import partial
from multiprocessing import get_context
from pathlib import Path

import pdfplumber

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from common.frontmatter import quote, render_frontmatter  # noqa: E402
from common.law_markdown import render_body  # noqa: E402
from common.law_model import Law, Node, Run, Source  # noqa: E402
from israel import pdf_text, scanned  # noqa: E402
from israel.extension_orders import LABELS, NOTES, Reader, plain  # noqa: E402
from israel.pdf_text import GAP, SUP, Unsupported, lines_of, logical  # noqa: E402
from israel.web import USER_AGENT, get_json  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
PAGES_DIR = ROOT / "treaties" / "israel"
CACHE_DIR = ROOT / "data" / "raw" / "israel" / "treaties"
SITE = "https://www.gov.il"
TEMPLATE = "45ea4b7c-a71b-427e-a6cd-bd3540ef9691"  # the ministry's collection of treaties
INDEX = "15032017"  # the entry that holds the index
_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_SYMBOLS = {"f06d": "μ", "f0b3": "≥", "f0a3": "≤", "f03c": "<"}  # of the font Symbol
_HIDDEN = re.compile("[\u200e\u200f\u202a-\u202e\u2066-\u2069\ufeff\u00ad]")
_POINTS = re.compile("[\u0591-\u05bd\u05bf-\u05c7]")


def hebrew(text: str) -> int:
    return len(re.findall("[א-ת]", text))


def latin(text: str) -> int:
    return len(re.findall("[A-Za-z]", text))


@dataclass
class Para:
    runs: list[Run]
    mark: str = ""
    centred: bool = False
    bold: bool = False
    note: bool = False
    listed: bool = False  # a line of a table of contents
    rows: list[list[list[Run]]] = field(default_factory=list)  # a table, in place of a paragraph

    @property
    def text(self) -> str:
        return plain(self.runs).strip()


# ─── From paragraphs to the page ────────────────────────────────────────────

_NUMBER = r"(?:\d{1,3}(?:\.\d{1,3})*[א-ת]?|[א-ת]{1,2}|[א-ת]\d|\d+[א-ת]|[ivxIVX]{1,5}|[a-z])"
_MARK = re.compile(rf"(\({_NUMBER}\)|{_NUMBER}[.)]|\d{{1,2}}(?:\.\d{{1,2}})+|[·•●–-])(?=\s|$)")
_PART = re.compile(r"(?:פרק|חלק|כותר|נספח|תוספת|מוסף|פרוטוקול|לוח)(?: ?[-–]? ?(?:[IVX]+|\d+|[א-ת]['׳]?|[א-ת]\"[א-ת]|[א-ת]{4,8}(?:[- ][א-ת]{3,6})?))?\s*[:.]?")
_TITLED = re.compile(r"סעיף ?(?:\d+[א-ת]?|[IVX]+)\s*[-–:]\s*(?=\S)")  # its name on the same line
_ARTICLE = re.compile(r"סעיף ?[-–]? ?(?:\d+[א-ת]?|[IVX]+|[א-ת]{1,2}['׳]?|[א-ת]\"[א-ת]|[א-ת]{4,8}(?:[- ][א-ת]{3,6})?)\s*[:.]?")


def _style(mark: str) -> str:
    inner = mark.strip("().")
    kind = ("dot" if not inner[:1].isalnum() else "n" + "." * inner.count(".") if inner[0].isdigit()
            else "א" if "א" <= inner[0] <= "ת" else "i" if re.fullmatch("[ivx]+", inner) else "I" if re.fullmatch("[IVX]+", inner) else "a")
    return kind + ("(" if mark.startswith("(") else ")" if mark.endswith(")") else ".")


def build(items: list[Para]) -> list[Node]:
    named = Counter(m[0] for p in items if (m := _TITLED.match(p.text)))
    for i, p in enumerate(items):  # a table of contents: the names that come again below
        if (m := _TITLED.match(p.text)) and named[m[0]] > 1 and any(_TITLED.match(q.text) for q in (items[i - 1:i] + items[i + 1:i + 2])):
            p.listed = True
    nodes: list[Node] = []
    notes: list[Node] = []
    stack: list[tuple[str, Node]] = []
    untitled: Node | None = None  # an article whose name is still to come
    for p in items:
        if p.rows:
            nodes.append(Node("table", rows=p.rows))
            stack, untitled = [], None
            continue
        text = p.text
        if p.note:
            notes.append(Node("paragraph", runs=p.runs))
            continue
        name = not p.mark and 1 < len(text) < 160 and not re.search(r"[;,.]$", text) and hebrew(text) > 1
        level = 0 if p.mark else 2 if _ARTICLE.fullmatch(text) else 1 if _PART.fullmatch(text) else 0
        if level:
            nodes.append(Node("heading", level=level, title=[Run(text.rstrip(" .:"))]))
            stack, untitled = [], nodes[-1]
        elif name and not p.listed and _TITLED.match(text) and len(text) < 110:
            nodes.append(Node("heading", level=2, title=p.runs))
            stack, untitled = [], None
        elif untitled and name and (p.centred or p.bold):
            untitled.title += [Run(" – "), *p.runs]
            untitled = None
        elif name and p.centred and p.bold and nodes:
            nodes.append(Node("heading", level=1, title=p.runs))
            stack, untitled = [], None
        else:
            untitled = None
            node = Node("paragraph", number=p.mark or None, runs=p.runs)
            if p.mark:
                style = _style(p.mark)
                deeper = p.mark.strip("().") in {"1", "א", "a", "i"} and nodes and re.search(r"[:–-]$", stack[-1][1].runs and plain(stack[-1][1].runs) or "") \
                    if stack else False
                if style in [s for s, _ in stack] and not deeper:
                    while stack.pop()[0] != style:
                        pass
            else:
                stack = []
            (stack[-1][1].children if stack else nodes).append(node)
            if p.mark:
                stack.append((style, node))
    if not any(n.kind == "heading" and n.level == 1 for n in nodes):
        for n in nodes:
            n.level = min(n.level, 1)
    if notes:
        nodes += [Node("heading", level=1, title=[Run(NOTES)]), *notes]
    return nodes


def split_mark(p: Para) -> Para:
    """A number written as text at the head of the paragraph."""
    if not p.mark and p.runs and p.runs[0].kind == "text" and (m := _MARK.match(p.runs[0].text.lstrip())):
        p.runs[0].text = p.runs[0].text.lstrip()[m.end():].lstrip()
        p.mark = m[1]
    return p


# ─── Word files ─────────────────────────────────────────────────────────────

def office(path: Path, to: str, folder: str) -> Path:
    subprocess.run(["soffice", f"-env:UserInstallation=file://{folder}/profile", "--headless", "--convert-to", to,
                    "--outdir", folder, str(path)], check=True, capture_output=True, timeout=180)
    return Path(folder) / f"{path.stem}.{to.split(':')[0]}"


def _squeeze(text: str) -> str:
    return re.sub(r"\s", "", _HIDDEN.sub("", text))


class Word:
    """A .doc file: its paragraphs come from the document, their automatic numbers from LibreOffice's plain text."""

    def __init__(self, path: Path):
        with tempfile.TemporaryDirectory() as folder:
            docx = office(path, "docx", folder)
            self.plain = office(docx, "txt:Text (encoded):UTF8", folder).read_text(encoding="utf-8-sig")
            with zipfile.ZipFile(docx) as archive:
                self.root = ET.fromstring(archive.read("word/document.xml"))
                notes = archive.read("word/footnotes.xml") if "word/footnotes.xml" in archive.namelist() else None
        self.notes = {n.get(_W + "id"): n for n in ET.fromstring(notes)} if notes else {}
        marked = [r for r in self.root.iter(_W + "footnoteReference")]
        own = [r for r in marked if r.get(_W + "customMarkFollows") not in (None, "0", "false")]  # "*" in place of a number
        self.numbers = {r.get(_W + "id"): str(i) for i, r in enumerate([r for r in marked if r not in own], 1)}
        self.numbers |= {r.get(_W + "id"): "*" for r in own}
        self.own = {r.get(_W + "id") for r in own}
        self.used: list[str] = []
        self._label()

    def runs(self, p) -> list[Run]:
        out: list[Run] = []
        for r in p.iter(_W + "r"):
            props = r.find(_W + "rPr")
            on = lambda tag: props is not None and props.find(_W + tag) is not None and props.find(_W + tag).get(_W + "val") not in ("0", "false")  # noqa: E731
            raised = props is not None and (v := props.find(_W + "vertAlign")) is not None and v.get(_W + "val")
            kind = {"superscript": "sup", "subscript": "sub"}.get(raised, "text")
            for e in r:
                if e.tag == _W + "footnoteReference":
                    i = e.get(_W + "id")
                    out.append(Run("", url=i) if i in self.own else Run(self.numbers[i], kind="sup", url=i))
                    continue
                text = {_W + "t": e.text or "", _W + "tab": " ", _W + "br": "\n", _W + "cr": "\n", _W + "noBreakHyphen": "-"}.get(e.tag, "")
                if e.tag == _W + "sym":
                    if not (text := _SYMBOLS.get(e.get(_W + "char", "").lower(), "")):
                        raise Unsupported("a symbol without text")
                text = _HIDDEN.sub("", text).replace("\xa0", " ")
                if not text or on("vanish"):
                    continue
                if out and out[-1].kind == kind and not out[-1].url:
                    out[-1].text += text
                else:
                    out.append(Run(text, kind=kind))
        return out

    def _label(self) -> None:
        lines = [x for x in map(_squeeze, self.plain.split("\n")) if x]
        self.labels, at = {}, 0
        for p in self.root.iter(_W + "p"):
            wanted = [x for x in map(_squeeze, plain(self.runs(p)).split("\n")) if x]
            if not wanted:
                if p.find(f"{_W}pPr/{_W}numPr") is not None and at < len(lines) and _MARK.fullmatch(lines[at]):
                    self.labels[p] = lines[at]
                    at += 1
                continue
            for i, w in enumerate(wanted):
                to = next((j for j in range(at, min(at + (400 if len(w) > 25 else 6), len(lines))) if lines[j].endswith(w)), None)
                if to is None:
                    if hebrew(w) and (p.find(f"{_W}pPr/{_W}numPr") is not None or self.root.find(f".//{_W}del") is None):
                        raise Unsupported(f"a paragraph LibreOffice reads differently: {w[:40]}")
                    continue
                if i == 0:
                    self.labels[p] = lines[to][:-len(w)]
                at = to + 1

    def para(self, p, side: str = "") -> Para:
        runs = self.runs(p)
        for r in runs:
            if r.url:
                self.used.append(r.url)
                r.url = None
            elif r.kind == "text":
                r.text = re.sub(r"[ \t]+", " ", r.text)
        while runs and not runs[-1].text.strip():
            runs.pop()
        if runs:
            runs[0].text, runs[-1].text = runs[0].text.lstrip(), runs[-1].text.rstrip()
        align = p.find(f"{_W}pPr/{_W}jc")
        bolds = [r for r in p.iter(_W + "r") if "".join(t.text or "" for t in r.iter(_W + "t")).strip()]
        is_bold = lambda r: any((b := r.find(f"{_W}rPr/{_W}{t}")) is not None and b.get(_W + "val") not in ("0", "false") for t in ("b", "bCs"))  # noqa: E731
        return split_mark(Para(runs, self.labels.get(p, ""), align is not None and align.get(_W + "val") == "center",
                               bool(bolds) and all(map(is_bold, bolds))))

    def items(self) -> list[Para]:
        out: list[Para] = []
        for block in self.root.find(_W + "body"):
            if block.tag == _W + "p":
                if hebrew(plain(self.runs(block))):
                    raise Unsupported("Hebrew text outside the two columns")
            elif block.tag == _W + "tbl":
                out += self.table(block)
        out += [Para([Run("" if i in self.own else self.numbers[i] , kind="text" if i in self.own else "sup"), Run(" " + " ".join(
            plain(self.runs(p)).strip() for p in self.notes[i].iter(_W + "p")).strip())], note=True) for i in self.used]
        return out

    def table(self, table) -> list[Para]:
        rows = [r.findall(_W + "tc") for r in table.findall(_W + "tr")]
        text = lambda cell: "".join(plain(self.runs(p)) for p in cell.iter(_W + "p"))  # noqa: E731
        sides = Counter()
        for row in rows:
            if len(row) > 1:
                sides["first"] += hebrew(text(row[0])) > latin(text(row[0]))
                sides["last"] += hebrew(text(row[-1])) > latin(text(row[-1]))
        first = sides["first"] > sides["last"]
        out: list[Para] = []
        for row in rows:
            half = max(1, len(row) // 2)
            mine, others = (row[:half], row[half:]) if first else (row[len(row) - half:][::-1], row[:len(row) - half])
            said = [t for c in row if (t := text(c).strip())]
            if len(said) > 1 and all(t.startswith("בשם") for t in said):
                mine, others = (row if first else row[::-1]), []  # the signatures stand side by side, all in Hebrew
            if any(hebrew(text(c)) > latin(text(c)) for c in others):
                raise Unsupported(f"Hebrew text in the other column: {text(others[0])[:40]}")
            if any(c.find(f".//{_W}tbl") is not None and hebrew(text(c)) for c in mine):
                raise Unsupported("a table inside a cell")
            cells = [[q for p in c.iter(_W + "p") if (q := self.para(p)).text or q.mark] for c in mine]
            if len(mine) == 1:
                out += cells[0]
            elif any(cells):
                joined = [[r for i, q in enumerate(c) for r in ([Run("\n")] if i else []) + ([Run(q.mark + " ")] if q.mark else []) + q.runs]
                          for c in cells]
                if out and out[-1].rows and len(out[-1].rows[0]) == len(joined):
                    out[-1].rows.append(joined)
                else:
                    out.append(Para([], rows=[joined]))
        return out


# ─── PDF files ──────────────────────────────────────────────────────────────

_FOOT = re.compile(r"כתבי אמנה, ?\d")
_IMPRINT = re.compile(r"ISSN|0334|המחיר \d|שקלים חדשים")  # on the last page


class Column:
    """The Hebrew column of a file printed for the official collection, or a file in Hebrew only."""

    def __init__(self, path: Path):
        self.path, self.crops, self.lines, self.notes, self.below = path, [], [], [], []
        self.reader = Reader([], False)
        with pdfplumber.open(path) as pdf:
            sizes = Counter(round(c["size"], 1) for p in pdf.pages for c in p.chars if "א" <= c["text"] <= "ת")
            self.body = sizes.most_common(1)[0][0]
            letters = "".join(c["text"] for p in pdf.pages for c in p.chars)
            self.single = latin(letters) < hebrew(letters) * 0.05  # Hebrew only
            for page in pdf.pages:
                self._page(page)
                page.close()
        # Some files name parentheses as they are read, others as they look.
        self.mirrored = {n: self._mirrored([x for x in self.lines if x.page == n], self._mirrored(self.lines, False))
                         for n in {x.page for x in self.lines}}

    @staticmethod
    def _mirrored(lines: list, otherwise: bool) -> bool:
        drawn = "\n".join(logical(x.visual) for x in lines)
        count = lambda pattern: len(re.findall(pattern, drawn, re.M))  # noqa: E731
        swapped = count(r"\)[^()\s]{1,4}\(") + count(r"^(?:\d{1,2}|[א-ת]{1,2})\((?!\S{1,3}\))")
        right = count(r"\([^()\s]{1,4}\)") + count(r"^(?:\d{1,2}|[א-ת]{1,2})\)")
        return otherwise if swapped == right else swapped > right

    def _page(self, page) -> None:
        chars = [pdf_text._repaired(c) for c in page.chars]
        rules = [r for r in page.lines + page.rects if r["width"] < 2 and r["height"] > 5
                 and page.width * 0.35 < r["x0"] < page.width * 0.65]
        n = page.page_number
        if feet := [x.top for x in lines_of(chars, n, self.body) 
                if (text := logical(x.visual)) and (x.top > page.height * 0.75 and _FOOT.search(text) or _IMPRINT.search(text))]:
            chars = [c for c in chars if c["bottom"] < min(feet) + 2]
        if self.single:
            keep = [x for x in lines_of(chars, n, self.body) if not pdf_text._furniture(x, page.height)]
            if keep:
                rules = [{"x0": 0, "top": keep[0].top + 11, "bottom": keep[-1].bottom - 11}]
        if not rules and n > 1 and self.crops and chars and not hebrew("".join(c["text"] for c in chars if c["x0"] < self.crops[-1][1])):
            rules = [{"x0": self.crops[-1][1] - 1, "top": min(c["top"] for c in chars), "bottom": max(c["bottom"] for c in chars)}]
        if not rules:
            if n == 1 or not hebrew("".join(c["text"] for c in chars)):
                return  # the cover, or an empty page
            raise Unsupported(f"page {n}: not in two columns")
        at = Counter(round(r["x0"]) for r in rules).most_common(1)[0][0]
        rules = [r for r in rules if abs(r["x0"] - at) < 3]
        top, bottom = min(r["top"] for r in rules) - 12, max(r["bottom"] for r in rules) + 12
        inside = lambda c: top <= (c["top"] + c["bottom"]) / 2 <= bottom  # noqa: E731
        ink = [c for c in chars if c["text"].strip()]
        rest = [c for c in ink if not inside(c)] if not self.single else []
        noting = False
        for line in lines_of(rest, n, self.body) if rest else []:
            text = logical(line.visual)
            row = [c for c in rest if line.top - 0.5 <= c["top"] and c["bottom"] <= line.bottom + 0.5]
            if not noting and hebrew(text) and not any(c["x0"] < at < c["x1"] or (c["x0"] < at) == ("א" <= c["text"] <= "ת") for c in row
                                                       if c["text"].isalpha()):
                top, bottom = min(top, line.top - 1), max(bottom, line.bottom + 1)  # the rule is shorter than the columns
            elif line.top > bottom and hebrew(text) and (noting or text.lstrip()[:1] in ("*", SUP)):
                if hebrew(text) < latin(text):
                    continue
                noting = True
                self.notes.append(line)
                self.below.append((n, 0, line.top - 2, page.width, line.bottom - line.top + 4))
            elif hebrew(text):
                raise Unsupported(f"page {n}: text outside the columns: {text[:40]}")
        if hebrew(found := "".join(c["text"] for c in ink if inside(c) and c["x1"] < at)):
            if hebrew(found) > 3:  # a reference to paragraph (א) may stand in the English text
                raise Unsupported(f"page {n}: Hebrew text in the other column: {re.findall('.{0,9}[א-ת]+', found)[:9]}")
        mine = [c for c in chars if inside(c) and c["x0"] >= at - 1]
        if feet:
            bottom = min(bottom, min(feet) - 1)
        self.crops.append((n, at + 1, top, page.width - at - 1, bottom - top))
        if not any(c["text"].strip() for c in mine):
            return
        lines = lines_of(mine, n, self.body)
        for x in lines:
            x.left, x.right = at + 6, 0
        self.lines += lines

    def runs(self, line, visual: str = "") -> list[Run]:
        visual = visual or line.visual.replace(GAP, " ")
        if self.mirrored.get(line.page):
            visual = visual.translate({40: 41, 41: 40})
        return self.reader._runs(visual, line.sups if SUP in visual else [])

    def items(self) -> list[Para]:
        right = Counter(round(x.x1) for x in self.lines).most_common(1)[0][0]
        left = Counter(round(x.x0) for x in self.lines).most_common(1)[0][0]
        steps = Counter(round(b.top - a.top, 1) for a, b in zip(self.lines, self.lines[1:]) if a.page == b.page and b.top > a.top)
        lead = steps.most_common(1)[0][0]
        out: list[Para] = []
        last = None
        for x in self.lines:
            runs = self.runs(x)
            text = plain(runs).strip()
            a, b = x.x0 - left, right - x.x1
            centred = min(a, b) > 22 and abs(a - b) < 14
            mark = _MARK.match(text)
            if x.gaps and not mark and x.x1 - x.x0 > 60:  # who signed, side by side
                cells = [self.runs(x, v) for v in reversed(x.visual.split(GAP))]
                if out and out[-1].rows and len(out[-1].rows[0]) == len(cells):
                    out[-1].rows.append(cells)
                else:
                    out.append(Para([], rows=[cells]))
                last = None
                continue
            again = last is not None and last.page == x.page and x.top - last.top < lead * 1.3
            if last is not None and last.page != x.page:  # a sentence that goes on over the page
                again = not re.search(r"[.;:]$", out[-1].text) and not centred and not out[-1].centred and last.x0 - left < 40
            if again and centred != out[-1].centred and abs(b) > 8 and not (out[-1].centred and centred):
                again = not centred and not out[-1].centred
            if again and mark and (x.x1 > last.x1 + 2 or last.x0 - left > 25 or re.search(r"[.;:]$", out[-1].text)):
                again = False
            before = out[-1].text if out else ""
            if last is not None and not mark and not centred and not x.bold and x.top - last.top < lead * 4 \
                    and not out[-1].centred and not out[-1].bold and last.x1 - last.x0 > (right - left) * 0.7 and re.search(r"[א-ת,]$", before):
                again = True  # a sentence that a blank line cuts
            if again and (_ARTICLE.fullmatch(before) or _PART.fullmatch(before)) and x.bold == out[-1].bold:
                again = False  # the name of the article, on the line below its number
            if (_ARTICLE.fullmatch(text) or _PART.fullmatch(text)) and x.bold or last is not None and last.page != x.page and x.bold != last.bold:
                again = False
            if again:
                out[-1].runs += [Run(" "), *runs]
            else:
                out.append(Para(runs, "", centred, x.bold))
            last = x
        out = [split_mark(p) for p in out if p.text or p.rows]
        opened = 0
        for x in self.notes:
            runs = self.runs(x)
            if opened and runs[0].kind != "sup" and not runs[0].text.lstrip().startswith("*"):
                out[-1].runs += [Run(" "), *runs]
            else:
                out.append(Para(runs, note=True))
                opened += 1
        return out

    def other(self, crops: list[tuple]) -> str:
        """The same column as pdftotext reads it."""
        read = lambda c: subprocess.run(["pdftotext", "-f", str(c[0]), "-l", str(c[0]), "-x", str(int(c[1])), "-y", str(int(c[2])),  # noqa: E731
                                         "-W", str(int(c[3]) + 1), "-H", str(int(c[4]) + 1), self.path, "-"],
                                        capture_output=True, text=True, check=True).stdout
        return "\n".join(map(read, crops))


# ─── The check ──────────────────────────────────────────────────────────────

def _words(text: str) -> tuple[Counter, Counter]:
    text = _POINTS.sub("", _HIDDEN.sub("", pdf_text.old_hebrew(re.sub("[\uf0e0-\uf0fa]+", lambda m: m[0][::-1], text))))
    return Counter(re.findall("[א-ת]+", text)), Counter(re.findall(r"\d+", text))


def differences(body: str, other: str, whole: bool, notes: str = "") -> list[str]:
    """Words and numbers of the page that another reader does not find in the file, and the other way round."""
    page = body.split("\n", 1)[1].replace(NOTES, "").replace("**", " ").replace("&amp;", "&")
    page = re.sub(r"\\(.)", r"\1", re.sub(r"<su[bp]>(.*?)</su[bp]>|<br/>|<[^>]+>", r" \1 ", page))
    (words, numbers), (theirs, digits) = _words(page), _words(other)
    more, more_digits = _words(notes)
    found = [w for w in words if w not in theirs and w not in more] \
        + [n for n in numbers if not any(n in d for d in [*digits, *more_digits])]
    joined = re.sub("[^א-ת]", "", _POINTS.sub("", page))
    return found + [w for w in theirs if w not in words and (len(w) < 6 or w not in joined)] + ([n for n in digits if n not in numbers and not any(n in d or d in n for d in numbers)] if whole else [])


def convert(path: Path, title: str) -> str:
    if path.suffix == ".pdf":
        file = Column(path)
        other, notes = file.other(file.crops), file.other(file.below)
    else:
        file, notes = Word(path), ""
        deleted = " ".join(t.text or "" for t in file.root.iter(_W + "delText"))  # tracked changes: LibreOffice prints them too
        foot = " ".join(t.text or "" for n in file.notes.values() for t in n.iter(_W + "t"))  # not in the plain text
        other = " ".join(w for w in re.split(r"\b", file.plain) if w not in deleted) + " " + foot
    items = file.items()
    if sum(hebrew(p.text) for p in items) < 300:
        raise Unsupported("no Hebrew text")
    law = Law("x", "israel", "he", title, "as_enacted", Source("", "", "", "", "", ""), body=build(items))
    body = render_body(law, LABELS, lambda run: None)
    if found := differences(body, other, path.suffix == ".pdf", notes):
        raise Unsupported(f"read differently: {len(found)}: {' '.join(found[:12])}")
    return body


# ─── The collection and its index ───────────────────────────────────────────

def fetch() -> None:
    """The list, then every file. Of the scans, 2 GB of them, only the fact that they are scans is kept."""
    (CACHE_DIR / "files").mkdir(parents=True, exist_ok=True)
    query = lambda at: get_json(f"{SITE}/he/api/DynamicCollector", body={  # noqa: E731
        "DynamicTemplateID": TEMPLATE, "QueryFilters": {"skip": {"Query": at}}, "From": at})
    total = query(0)["TotalResults"]
    with ThreadPoolExecutor(3) as pool:
        found = {x["UrlName"]: x for page in pool.map(query, range(0, total, 20)) for x in page["Results"]}
    (CACHE_DIR / "list.json").write_text(json.dumps(list(found.values()), ensure_ascii=False), encoding="utf-8")
    known = _files()
    jobs = [(f"{i}__{k}", address(e, k)) for i, e in found.items() for k in range(len(e["Data"].get("file") or []))]
    with ThreadPoolExecutor(5) as pool, open(CACHE_DIR / "info.jsonl", "a", encoding="utf-8") as info:
        for line in pool.map(_download, [j for j in jobs if j[0] not in known]):
            info.write(json.dumps(line, ensure_ascii=False) + "\n")


def _download(job: tuple[str, str]) -> dict:
    key, url = job
    path = CACHE_DIR / "files" / f"{key}{Path(url).suffix.lower()}"
    for wait in (5, 10, 20, None):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": USER_AGENT}), timeout=90) as answer:
                path.write_bytes(answer.read())
            break
        except OSError:
            if wait is None:
                raise
            time.sleep(wait)
    if path.suffix != ".pdf":
        return {"key": key}
    run = lambda *a: subprocess.run([*a, path], capture_output=True, text=True, errors="replace").stdout  # noqa: E731
    pages = int(m[1]) if (m := re.search(r"Pages: +(\d+)", run("pdfinfo"))) else 1
    images = [x.split() for x in run("pdfimages", "-list").splitlines()[2:]]
    large = {x[0] for x in images if int(x[3]) > 1000 and int(x[4]) > 1000}
    if len(run("pdffonts").splitlines()) > 2 and len(large) < pages * 0.8:
        return {"key": key}
    path.unlink()
    return {"key": key, "scan": 1}


def _files() -> dict[str, dict]:
    path = CACHE_DIR / "info.jsonl"
    return {x["key"]: x for x in map(json.loads, path.read_text(encoding="utf-8").splitlines())} if path.exists() else {}


def address(entry: dict, k: int) -> str:
    name = entry["Data"]["file"][k]["FileName"]
    return f"{SITE}/BlobFolder/dynamiccollectorresultitem/{urllib.parse.quote(entry['UrlName'])}/he/{urllib.parse.quote(name)}"


def _index_pages(path: Path, numbers: list[int]) -> list[list[str]]:
    """Rows of the index: number, volume, page, subject, party, name, (empty), place and date, in force."""
    out = []
    with pdfplumber.open(path, pages=numbers) as pdf:
        for page in pdf.pages:
            for table in page.find_tables():
                rows: dict[int, list] = {}
                for x0, top, x1, bottom in table.cells:
                    rows.setdefault(round(top), []).append((-x1, x0, top, x1, bottom))
                edge = min(c[0] for c in table.cells)
                for top in sorted(rows):
                    cells = [c[1:] for c in sorted(rows[top])]
                    if len(cells) == 8:  # the last column runs off the edge of the paper, without a line around it
                        cells.append((-500, cells[0][1], edge, max(c[3] for c in cells)))
                    out.append([_index_cell(page, *c) for c in cells])
            page.close()
    return out


def _index_cell(page, x0: float, top: float, x1: float, bottom: float) -> str:
    chars = [c for c in page.chars if x0 <= (c["x0"] + c["x1"]) / 2 < x1 and top <= (c["top"] + c["bottom"]) / 2 < bottom]
    lines = [x.visual.replace(GAP, " ") for x in lines_of(chars, 1, 10)] if any(c["text"].strip() for c in chars) else []
    return "\n".join(v if latin(v) and not hebrew(v) else logical(v) for v in lines)


def index(path: Path) -> dict[int, list[dict]]:
    with pdfplumber.open(path) as pdf:
        pages = len(pdf.pages)
    out: dict[int, list[dict]] = {}
    with ProcessPoolExecutor() as pool:
        rows = [r for part in pool.map(partial(_index_pages, path), [list(range(i, min(i + 15, pages + 1))) for i in range(1, pages + 1, 15)]) for r in part]
    for row in rows:
        if len(row) == 9 and re.fullmatch(r"\d+", row[0]):
            name = " ".join(x for x in row[5].split("\n") if hebrew(x) >= latin(x) and hebrew(x))
            out.setdefault(int(row[0]), []).append(
                {"subject": " ".join(row[3].split()), "party": " ".join(row[4].split()), "name": name, "signed": " ".join(row[7].split()),
                 "force": " ".join(row[8].split())})
    return out


_DAY = re.compile(r"(?<![\d.])(\d{1,2})\.(\d{1,2})\.(\d{4}|\d\d)(?!\d)")


def day(text: str, number: int) -> str | None:
    """The one date of a cell. A year of two digits is of the last century, unless the treaty is of about 2000."""
    found = _DAY.findall(text)
    if len(found) != 1:
        return None
    d, m, y = map(int, found[0])
    if y < 100:
        if number > 1200 and y < 50:
            return None
        y += 1900
    return f"{y}-{m:02}-{d:02}" if 1 <= d <= 31 and 1 <= m <= 12 and 1850 < y < 2020 else None


# Names that the index writes in several ways.
_SAME = {
    "הממלכה המאוחדת של בריטניה הגדולה ואירלנד הצפונית": "בריטניה", "הממלכה המאוחדת": "בריטניה", "בריטניה הגדולה": "בריטניה",
    "אורוגואי": "אורוגוואי", "אזארביג'ן": "אזרבייג'ן", "אזרביג'אן": "אזרבייג'ן", "דומיניקינית הרפובליקה ה": "הרפובליקה הדומיניקנית",
    "דומיניקנית הרפובליקה ה": "הרפובליקה הדומיניקנית", "דניה": "דנמרק", "האומות המואחדות": "האומות המאוחדות", 'או"מ': "האומות המאוחדות",
    "קזחסטאן": "קזחסטן", "שבדיה": "שוודיה", "הפדרציה הרוסית": "רוסיה", "הרפובליקה העממית של סין": "סין", "הרפובליקה הסלובקית": "סלובקיה",
    "הרפובליקה הצ'כית": "צ'כיה", "הרפובליקה של קוריאה": "קוריאה", "הארגון האירופי למחקר גרעיני (CERN(": "הארגון האירופי למחקר גרעיני",
    "גרוזיה": "גאורגיה", "גיאורגיה": "גאורגיה", "תורכיה": "טורקיה", "מאלגאש": "מדגסקר", "מלגאש": "מדגסקר", "הרפובליקה המלגאשית": "מדגסקר",
    "הקהילה אירופית": "הקהילה האירופית", "מישיגן": "ארצות הברית (מישיגן)", "ניו יורק": "ארצות הברית (ניו יורק)",
    "דרום קרוליינה": "ארצות הברית (דרום קרוליינה)", 'ארה"ב (פלורידה)': "ארצות הברית (פלורידה)", "הלווטיה": "שווייץ",
    "בהאמה, איי": "איי בהאמה", "וולטה העילית": "בורקינה פאסו", "דהומיי": "בנין", "סוואזילנד": "אסוואטיני", "בורמה": "מיאנמר",
    "OECD": "הארגון לשיתוף פעולה ולפיתוח כלכלי",
    "בטחון סוציאלי": "ביטחון סוציאלי", "זכויות כלכליות חברתיות ותרבו-תיות": "זכויות כלכליות חברתיות ותרבותיות", "קנייו רוחני": "קניין רוחני",
    "הארגון המטאורולוגי עולמי": "הארגון המטאורולוגי העולמי", "קהיליה הכלכלית האירופאית": "הקהיליה הכלכלית האירופית",
    "קהיליה הכלכלית האירופית": "הקהיליה הכלכלית האירופית", "ארגון הבין-ממשלתי המייעץ לעניינים": "הארגון הבין-ממשלתי המייעץ לעניינים ימיים",
    "ארגון הימי הבינלאומי": "הארגון הימי הבינלאומי",
}
_NOT_PARTIES = {"פרוטוקול מונטריאול", "רוטרדם", "תיקוני טעויות"}


def turned(name: str) -> str:
    """The index writes "קוריאה, הרפובליקה של" and "רוסית, הפדרציה ה"."""
    name = re.sub(r"(?<=[א-ת])- (?=[א-ת])", "-", name)
    head, comma, tail = name.partition(", ")
    if comma and tail.endswith(" של"):
        name = f"{tail} {head}"
    elif comma and (tail == "ה" or tail.endswith(" ה")):
        name = f"{tail}{head}"
    return _SAME.get(name, name)


def _stems(text: str) -> set[str]:
    return {re.sub("^(?:ול|וב|וה|של|[ובלהמש])(?=[א-ת]{3})", "", w)[:4] for w in re.findall('[א-ת"]{3,}', text)} - {"מדינ", "ישרא", "ממשל", "רפוב"}


def matching(title: str, rows: list[dict]) -> dict | None:
    """The row of the index that speaks of this treaty: a few numbers in the list are of another one."""
    best, score = None, 0.0
    mine = _stems(title)
    for row in rows:
        theirs = _stems(f"{row['name']} {row['party']}")
        same = len(mine & theirs) / max(1, min(len(mine), len(theirs)))
        if same > score:
            best, score = row, same
    return best if score >= 0.6 else None


def describe(entry: dict, rows: dict[int, list[dict]]) -> dict:
    title = " ".join(entry["Data"]["nameamana"].split()).lstrip("- ")
    number = int(m[1]) if (m := re.match(r"\D*(\d+)", str(entry["Data"].get("number") or ""))) else None
    row = matching(title, rows.get(number, [])) or {}
    signed = day(row.get("signed", ""), number or 0)
    subject = re.split(r"[;,(]| - |(?<=פעולה טכני)-", turned(row.get("subject", "")))[0].strip()
    party = turned(row.get("party", ""))
    return {
        "id": entry["UrlName"], "number": number, "title": title,
        "subject": _SAME.get(subject, subject) or None if "טעויות" not in subject else None,
        "party": party if party and party not in _NOT_PARTIES else None,
        "year": int(signed[:4]) if signed else None, "signed": signed, "in_force": day(row.get("force", ""), number or 0),
        "files": [address(entry, k) for k in range(len(entry["Data"].get("file") or []))],
    }


def shorter(title: str) -> str:
    title = title.rstrip(". ")
    return title if len(title) <= 90 else title[:90].rsplit(" ", 1)[0].rstrip(" ,-(") + "…"


def frontmatter(t: dict, recognised: bool = False) -> str:
    lines = [f"title: {quote(t['title'])}", "hide_table_of_contents: true"]
    lines += [f"{k}: {t[k]}" for k in ("number", "year", "signed", "in_force") if t[k]]
    lines += [f"{k}: {quote(t[k])}" for k in ("subject", "party") if t[k]]
    lines += [f"source_name: {quote('משרד המשפטים, מאגר כתבי אמנה, gov.il')}", f"source_url: {quote(t['files'][0])}",
              *(["source_files:", *(f"  - {quote(url)}" for url in t["files"])] if len(t["files"]) > 1 else []),
              *([scanned.MARK] if recognised else []), "generated_by: pipeline/israel/treaties.py"]
    return render_frontmatter(lines)


def convert_scan(t: dict) -> tuple[str, str]:
    law = Law("x", "israel", "he", t["title"], "as_enacted", Source("", "", "", "", "", ""))

    def render(items: list[Para]) -> str:
        law.body = build([split_mark(p) for p in items])
        return render_body(law, LABELS, lambda run: run.url)

    bodies, reasons = [], []
    for k, url in enumerate(t["files"]):
        pages = scanned.read("treaties", f"{t['id']}__{k}")
        body, reason = "", "scan"
        for tables in (False, True) if pages else ():
            try:
                body, reason = scanned.body_of(pages, Para, render, url, tables=tables), ""
                break
            except Unsupported as e:
                reason = f"scan: {e}"
        bodies.append(body)
        reasons.append(reason)
    if len(bodies) == 1:
        return (frontmatter(t, recognised=True) + bodies[0], "") if bodies[0] else ("", reasons[0])
    if not bodies[0] or sum(map(bool, bodies)) * 2 < len(bodies):
        return "", "scan: most of its files, or the first: " + next(r for r in reasons if r).removeprefix("scan: ")
    out = [bodies[0].split("\n", 1)[0], ""]
    for n, (body, url) in enumerate(zip(bodies, t["files"]), 1):
        out += [f"## קובץ {n} מתוך {len(bodies)}", "",
                body.split("\n", 1)[1].strip() if body else f"- [הקובץ לא זוהה בוודאות ואינו מוצג כאן. [לצפייה בקובץ המקורי]({url})]", ""]
    return frontmatter(t, recognised=True) + "\n".join(out), ""


_FOOT_LINE = re.compile(r"(?m)^- (?![^\n]* \d{2,3} [א-ת]+ )(?:\d{1,3} )?כתבי אמנה,? \d+,? כרך \d+\.? ?[-–][^\n]{0,140}\n\n?")


def convert_one(t: dict) -> tuple[str, str]:
    """(page, reason there is none). Of a file whose own text cannot be used, what Vision read may be."""
    page, reason = convert_text(t)
    if not page and not reason.startswith("scan"):
        page, seen = convert_scan(t)
        reason = "" if page else f"{reason}; {seen}"
    if scanned.MARK in page[:3000]:
        page = _FOOT_LINE.sub("", page)  # a running foot that stood in the middle of the scan
    page = re.sub(r"(?<=[ (])\)(\d{1,2})\((?= )", r"(\1)", page)
    return page, reason


def convert_text(t: dict) -> tuple[str, str]:
    files = sorted((CACHE_DIR / "files").glob(f"{t['id']}__*"))
    if len(files) != len(t["files"]):
        return convert_scan(t)
    if len(files) > 1:
        return "", "in several files"
    try:
        body = convert(files[0], t["title"])
    except Unsupported as e:
        return "", str(e)
    return frontmatter(t) + body, ""


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--fetch", action="store_true", help="download first (about 2.5 GB, of which 215 MB are kept)")
    parser.add_argument("--dry-run", action="store_true", help="convert and check, write nothing")
    args = parser.parse_args()
    if args.fetch:
        fetch()
    entries = json.loads((CACHE_DIR / "list.json").read_text(encoding="utf-8"))
    rows = index(CACHE_DIR / "files" / f"{INDEX}__0.pdf")
    listed = [describe(e, rows) for e in entries if e["Data"].get("file") and e["UrlName"] != INDEX and "ימת מונחים" not in e["Data"]["nameamana"]]
    scanned.vocabulary()  # once, for all the processes
    with ProcessPoolExecutor(mp_context=get_context("fork")) as pool:
        results = list(pool.map(convert_one, listed, chunksize=4))
    pages = {t["id"]: page for t, (page, _) in zip(listed, results) if page}
    others = [{**t, "reason": reason} for t, (_, reason) in zip(listed, results) if t["id"] not in pages]  # missing.py makes their pages
    if not args.dry_run:
        PAGES_DIR.mkdir(parents=True, exist_ok=True)
        for old in PAGES_DIR.glob("*.md"):
            if old.stem not in {"index", "page", *pages}:
                old.unlink()
        for i, page in pages.items():
            (PAGES_DIR / f"{i}.md").write_text(page, encoding="utf-8")
        (PAGES_DIR / "without-text.json").write_text(json.dumps(others, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    for t, (_, reason) in zip(listed, results):
        if reason and not reason.startswith("scan"):
            print(f"FAIL  {t['id']}  {t['title'][:90]}\n        {reason[:200]}")
    print(f"{len(listed)} listed, {len(pages)} converted, {sum(scanned.MARK in p[:3000] for p in pages.values())} of them from scans, "
          f"{sum(bool(t['subject']) for t in listed)} found in the index")
    for reason, n in Counter(re.sub(r"[\d.]+%?", "…", r) for _, r in results if r.startswith("scan")).most_common():
        print(f"  {n:5} {reason}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
