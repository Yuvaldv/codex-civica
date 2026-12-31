#!/usr/bin/env python3
"""Law of Bavaria: the XML that BAYERN.RECHT offers for every text -> Markdown. Run by states_convert.py.

https://www.gesetze-bayern.de/Content/Zip/<id> is a ZIP file with one XML file. The terms of the site allow every use.
A tag that is not known here is an error, and every letter of the source must be on the page.
"""
from __future__ import annotations

import re
import sys
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "pipeline"))

from common.law_markdown import render_body  # noqa: E402
from common.law_model import Law, Node, Run, Source, walk  # noqa: E402
from germany import check  # noqa: E402
from germany.orders import letters  # noqa: E402

SPACE = re.compile(r"\s+")
FILES = "/img/germany/bayern"
INLINE = {"verweis.norm", "v.norm", "v.abk", "span", "kurzbezeichnung", "amtlicheAbk"}
TEXTS = {"annex.einleitungssatz.text", "absatz.text", "annex.text", "einleitungssatz.text"}
BLOCKS = {"p", "ul", "li", "symbol", "absatz.text", "jurAbsatz", "absatz.nr"}


class Page:
    def __init__(self, path: Path):
        self.root = ET.parse(path).getroot()
        self.id = self.root.find(".//dokumentation").get("dokid")
        self.notes: list[tuple[str, list[Node]]] = []
        self.unknown: Counter = Counter()
        self.anchors = {self.squeeze(x.findtext("para.nr") or ""): x.get("einzelnormid") for x in self.root.iter("einzelnorm")}
        self.nodes: list[Node] = []
        self.old = False
        self.quotes: list[str] = []  # marks around a new wording: an attribute in the source, not words
        self.files: list[str] = []
        title = self.root.find("kopf/angaben.versabh/titelangaben")
        self.inline(title)
        self.nodes += self.footnotes()  # the notes to the title
        for x in self.parts():
            self.part(x, 1)

    def parts(self) -> list[ET.Element]:
        """The text: also the annexes that stand after <rumpf>. The history is shown above the text."""
        out = []
        for x in self.root:
            if x.tag == "rumpf":
                out += [y for y in x if y.tag not in ("aenderungsverlauf", "normzitat")]
            elif x.tag != "kopf":
                out.append(x)
        return out

    @staticmethod
    def squeeze(text: str) -> str:
        return SPACE.sub(" ", text).strip()

    def inline(self, x: ET.Element, whole: bool = True) -> list[Run]:
        """The words of an element, without its lists and paragraphs below the first. whole: its first and last spaces do not count."""
        out = [Run(SPACE.sub(" ", x.text or ""))]
        for k, y in enumerate(x):
            # "Art. 68 in der bis zum 31. Dezember 2007 geltenden Fassung": that is not the Art. 68 on this page.
            after = "".join([y.tail or ""] + ["".join(z.itertext()) + (z.tail or "") for z in list(x)[k + 1:]])
            self.old = self.old if x.tag == "verweis.norm" else y.tag == "verweis.norm" and bool(re.match(r"[^.;]{0,40}(?:\b(?:Abs|Nr|Nrn|Satz)\. ?[^.;]{0,30}){0,4}\bin (?:der|einer der) [^;]{0,80}Fassung", SPACE.sub(" ", after)))
            if y.tag == "satz.nr":  # the number of a sentence, as the source prints it: small and raised
                out.append(Run(self.squeeze("".join(y.itertext())), "sup"))
            elif y.tag == "br":
                out.append(Run("\n"))
            elif y.tag == "fn.call":
                mark = self.squeeze("".join(y.find("fn.text").itertext())) or "*"  # a note without a sign in the source
                out.append(Run(mark, "sup"))
                self.notes.append((mark, self.blocks(y.find("fn.def"))))
            elif y.tag in ("sup", "sub"):
                out.append(Run(SPACE.sub(" ", "".join(y.itertext())), y.tag))
            elif y.tag == "v.norm" and not self.old and y.get("ersatz") == self.id and (goal := next((a for n, a in self.anchors.items() if re.sub(r"^(Art\.|§) ", "", n) == self.squeeze("".join(y.itertext()))), None)):
                out.append(Run("", "link", url="#" + goal.lower(), runs=self.inline(y, False)))
            elif y.tag in ("v.norm", "v.abk") and not self.old and (goal := y.get("ersatz")) and goal != self.id and re.fullmatch(r"[\w-]+", goal):
                words = self.inline(y, False)
                place = "#" + self.squeeze("".join(y.itertext())).replace(" ", "") if y.tag == "v.norm" else ""
                out.append(Run("", "link", url=f"bayern:{goal}{place}", runs=words) if not any(r.kind == "link" for r in words) else Run("", runs=words))
            elif y.tag == "a" and re.fullmatch(r"resources/[\w.-]+", y.get("href") or ""):
                name = y.get("href").split("/")[1]
                self.files.append(name)
                out.append(Run("", "link", url=f"{FILES}/{name}", runs=self.inline(y, False)))
            elif y.tag == "a" and re.match(r"https?://[^\s()]+$", y.get("href") or ""):
                out.append(Run("", "link", url=y.get("href"), runs=self.inline(y, False)))
            elif y.tag == "graphic" and re.fullmatch(r"[\w.-]+", y.get("FileRef") or ""):
                self.files.append(y.get("FileRef"))
                out.append(Run(y.get("Desc") or "Abbildung", "image", url=f"{FILES}/{y.get('FileRef')}"))
            elif y.tag in INLINE:
                out += self.inline(y, False)
            else:
                self.unknown[y.tag] += 1
                out += self.inline(y, False)
            out.append(Run(SPACE.sub(" ", y.tail or "")))
        return self.trim(out) if whole else [r for r in out if r.text or r.runs]

    @staticmethod
    def trim(runs: list[Run]) -> list[Run]:
        runs = [r for r in runs if r.text or r.runs]
        if runs and runs[0].kind == "text":
            runs[0] = Run(runs[0].text.lstrip(" "))
        if runs and runs[-1].kind == "text":
            runs[-1] = Run(runs[-1].text.rstrip(" "))
        return [r for r in runs if r.text or r.runs]

    def inline_all(self, x: ET.Element) -> list[Run]:
        out: list[Run] = []
        for p in ([x] if not list(x.findall("p")) else x.findall("p")):
            out += ([Run("\n")] if out else []) + self.inline(p)
        return out

    def blocks(self, x: ET.Element) -> list[Node]:
        """Paragraphs and lists below each other. A list belongs to the paragraph before it."""
        out: list[Node] = []
        if (x.text or "").strip():
            out.append(Node("paragraph", runs=[Run(self.squeeze(x.text))]))
        for y in x:
            if y.tag == "p":
                if runs := self.inline(y):
                    out.append(Node("paragraph", runs=runs))
            elif y.tag == "ul":
                items = [self.item(z) for z in y]
                if out and out[-1].kind == "paragraph":
                    out[-1].children += items
                else:
                    out += items
            elif y.tag == "jurAbsatz":
                out.append(self.item(y))
            elif y.tag in ("symbol", "absatz.nr", "annex.nummer", "annex.titel"):
                pass
            elif y.tag in TEXTS:
                out += self.blocks(y)
            elif y.tag == "table":
                out.append(self.table(y))
            elif y.tag == "Aenderungsinhalt":
                out += self.new_wording(y)
            else:
                self.unknown[y.tag] += 1
            if (y.tail or "").strip():
                out.append(Node("paragraph", runs=[Run(self.squeeze(y.tail))]))
        return out

    def new_wording(self, x: ET.Element) -> list[Node]:
        """What an amending provision puts into another law: provisions, not sections of this one."""
        out: list[Node] = []
        for y in x:
            if y.tag != "einzelnorm":
                line = ET.Element("x")
                line.append(y)
                out += self.blocks(line)
                continue
            head = [r for t in ("para.nr", "para.titel") if (z := y.find(t)) is not None for r in (*self.inline_all(z), Run(" "))]
            if any(r.text.strip() or r.runs for r in head):
                out.append(Node("paragraph", runs=self.trim(head)))
            for z in y:
                if z.tag == "jurAbsatz":
                    item = self.item(z)
                    out += [item] if item.number or item.runs else item.children
                elif z.tag not in ("para.nr", "para.titel"):
                    self.unknown[z.tag] += 1
        if (mark := x.get("hochkomma")) and out:
            opening = {"“": "„", "‘": "‚", "”": "„"}.get(mark, mark)
            first, last = out[0], out[-1]
            while last.children:
                last = last.children[-1]
            if first.kind == last.kind == "paragraph":
                self.quotes += [opening, mark]
                if first.number:
                    first.number = opening + first.number
                else:
                    first.runs.insert(0, Run(opening))
                last.runs.append(Run(mark))
        return out

    def cell(self, x: ET.Element) -> list[Run]:
        """What stands in one cell: paragraphs and lists, each on its own line."""
        out: list[Run] = []
        def add(nodes: list[Node]) -> None:
            for n in nodes:
                if n.kind != "paragraph":
                    self.unknown["table in a table"] += 1
                runs = ([Run(n.number + " ")] if n.number else []) + n.runs
                out.extend(([Run("\n")] if out and runs else []) + runs)
                add(n.children)
        add(self.blocks(x))
        return out

    def table(self, x: ET.Element) -> Node:
        node = Node("table")
        for y in x:
            if y.tag not in ("colgroup", "thead", "tbody", "tfoot"):
                self.unknown["table/" + y.tag] += 1
        head = x.find("thead")
        node.header_rows = len(head.findall("tr")) if head is not None else 0
        for i, row in enumerate(z for part in ("thead", "tbody", "tfoot") for y in x.findall(part) for z in y.findall("tr")):
            cells = [z for z in row if z.tag in ("td", "th")]
            node.rows.append([self.cell(z) for z in cells])
            for k, z in enumerate(cells):
                across, down = int(z.get("colspan") or 1), int(z.get("rowspan") or 1)
                if across > 1 or down > 1:
                    node.spans.append([i, k, across, down])
        return node

    def item(self, x: ET.Element) -> Node:
        mark = x.find("symbol") if x.tag == "li" else x.find("absatz.nr")
        head = self.inline(mark) if mark is not None else []
        if any(r.kind == "sup" for r in head):  # the number may carry a note
            number, sign = head[0].text.strip(), head[1:] + [Run(" ")]
        else:
            number, sign = self.squeeze("".join(mark.itertext())) if mark is not None else None, []
        inner = self.blocks(x)
        first = inner.pop(0) if inner and inner[0].kind == "paragraph" and not inner[0].number else Node("paragraph")
        return Node("paragraph", number=number or None, runs=sign + first.runs, children=first.children + inner)

    def footnotes(self) -> list[Node]:
        out = []
        for mark, inner in self.notes:
            first = inner.pop(0) if inner and inner[0].kind == "paragraph" and not inner[0].number else Node("paragraph")
            out.append(Node("paragraph", number=mark, runs=first.runs, children=first.children + inner))
        self.notes = []
        return out

    def part(self, x: ET.Element, level: int) -> None:
        if x.tag in ("einleitungssatz", "annex.einleitungssatz"):  # the words before the first section
            self.nodes += self.blocks(x) + self.footnotes()
        elif x.tag == "gliederung":
            head = [self.inline_all(z) for t in ("gliederung.nr", "gliederung.titel") if (z := x.find(t)) is not None and "".join(z.itertext()).strip()]
            self.nodes.append(Node("heading", level=level, title=self.trim([r for h in head for r in (*h, Run(" "))])))
            for y in x:
                if y.tag == "gliederung.text":
                    self.nodes += self.blocks(y)
                elif y.tag not in ("gliederung.nr", "gliederung.titel"):
                    self.part(y, level + 1)
            self.nodes += self.footnotes()
        elif x.tag == "einzelnorm":
            title = x.find("para.titel")
            number = self.inline(x.find("para.nr")) or [Run()]  # may carry a note
            name = self.inline_all(title) if title is not None else []
            node = Node("section", number=number[0].text, title=number[1:] + ([Run(" ")] if number[1:] and name else []) + name, anchor=x.get("einzelnormid").lower())
            for y in x:
                if y.tag == "jurAbsatz":
                    item = self.item(y)
                    node.children += [item] if item.number or item.runs else item.children  # a table alone gets no empty line above it
                elif y.tag not in ("para.nr", "para.titel"):
                    self.unknown[y.tag] += 1
            node.children += self.footnotes()
            self.nodes.append(node)
        elif x.tag == "annex":
            for y in [y for y in x.iter("annex.koerper") for y in y.findall("annex.nummer") if y.get("int")]:
                y.clear()  # the number once more, for the site's own table of contents
            head = [self.inline_all(y) for t in ("annex.nummer", "annex.titel") for y in (*x.findall(t), *x.findall("annex.koerper/" + t)) if "".join(y.itertext()).strip()]
            self.nodes.append(Node("heading", level=level, title=[r for h in head for r in (*h, Run(" "))]))
            for y in x:
                if y.tag == "annex.koerper":
                    for z in y:
                        if z.tag in ("gliederung", "einzelnorm", "annex.einleitungssatz"):
                            self.part(z, level + 1)
                        elif z.tag not in ("annex.nummer", "annex.titel"):
                            line = ET.Element("x")
                            line.append(z)
                            self.nodes += self.blocks(line)
                elif y.tag not in ("annex.nummer", "annex.titel"):
                    self.unknown[y.tag] += 1
            self.nodes += self.footnotes()
        else:
            self.unknown[x.tag] += 1


def printed(x: ET.Element) -> str:
    """The words of the source, with a space at the edges of what is not inside a line."""
    apart = "" if x.tag in INLINE or x.tag in ("sup", "sub", "a", "satz.nr", "fn.call") else " "
    return apart + (x.text or "") + "".join(printed(y) + (y.tail or "") for y in x) + apart


def convert(path: Path) -> tuple[str, dict, str, list[str], dict]:
    page = Page(path)
    head = page.root.find("kopf/angaben.versabh")
    lines = [Page.squeeze(x) for x in "".join("\n" if y.tag == "br" else (y.text or "") for y in head.find("titelangaben").iter()).split("\n")]
    for y in head.find("titelangaben").iter("br"):
        y.text = "\n"
    full = "".join(head.find("titelangaben").itertext())
    title = Page.squeeze(re.split(r"\sVom \d|\(BayRS|\(GVBl", full)[0]) or lines[0]
    law = Law(page.id, "germany", "de", title, "consolidated", Source("", "", "", "", "", ""), body=page.nodes)
    body = render_body(law, {}, lambda run: run.url)
    rump = page.root.find("rumpf")
    title_notes = head.findall("titelangaben//fn.call")
    # A note stands twice on the page: its sign in the text and again before the note.
    signs = "".join("".join(y.find("fn.text").itertext()).strip() or "**" for x in page.parts() for y in x.iter("fn.call"))
    signs += "".join("".join(y.find("fn.text").itertext()).strip() or "*" for y in title_notes)
    source = letters("".join(t for x in page.parts() for t in x.itertext()) + "".join("".join(y.find("fn.def").itertext()) for y in title_notes) + signs + "".join(page.quotes))
    ours = letters("".join(check.page_words(body.split("\n", 1)[1])))
    errors = [f"unknown tags {dict(page.unknown)}"] if page.unknown else []
    if source != ours:
        errors.append(f"letters lost {dict((source - ours).most_common(9))}, added {dict((ours - source).most_common(9))}")
    # Words that run together on the page only: every word of the page must be one of the source.
    known = set(SPACE.sub(" ", printed(page.root)).split())
    if glued := [w for w in check.page_words(body.split("\n", 1)[1]) if len(w) > 3 and w not in known and re.search(r"[a-zäöüß]{3}[A-ZÄÖÜ][a-zäöüß]{2}|[a-z)][.,;][A-ZÄÖÜ][a-z]", w)]:
        errors.append(f"glued words {glued[:5]}")
    dates = page.root.find(".//ausfertigungsdatum")
    fields = {
        "title": title, "publication_date": dates.text if dates is not None else None, "this_version_from": head.findtext("inkraft"),
        "status": Page.squeeze("".join(rump.find("normzitat").itertext())) if rump.find("normzitat") is not None else None,
        "classification": Page.squeeze(head.findtext("gliederungsNr.BayRS") or ""), "abbreviation": Page.squeeze(head.findtext("amtlicheAbk") or ""),
        "source_built_at": page.root.get("builddate"),
    }
    anchors = {re.sub(r"^(Art\.|§) ?", "", n).replace(" ", ""): a.lower() for n, a in page.anchors.items() if n}
    return page.id, fields, body, errors, {"files": page.files, "anchors": anchors}
