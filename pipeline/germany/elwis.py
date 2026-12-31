#!/usr/bin/env python3
"""The wording of today of five waterway regulations of which "Gesetze im Internet" has only the heading, from ELWIS, the
information service of the Federal Waterways and Shipping Administration (open data; unchanged, with the source named).

  python pipeline/germany/convert.py --all       first: it writes the pages, without these texts
  python pipeline/germany/elwis.py [--fetch] [--dry-run]

ELWIS has a page for each provision, and the whole as a PDF. The text comes from the pages; every word is compared with
the PDF. A form that exists only as a PDF (Anlage 2) is set again as a table, and its words are compared as well.
"""
from __future__ import annotations

import argparse
import html
import json
import re
import subprocess
import sys
import time
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "pipeline"))

from common.law_markdown import render_body  # noqa: E402
from common.law_model import Law, Node, Run, Source  # noqa: E402
from germany import signs  # noqa: E402
from germany import check  # noqa: E402

RAW = ROOT / "data/raw/germany/elwis"
LAW = "https://www.elwis.de/DE/Schifffahrtsrecht/"
PILOTS = LAW + "Seeschifffahrtsrecht/Seelotswesen/Revierlotsverordnungen/"
NAME = "ELWIS, Wasserstraßen- und Schifffahrtsverwaltung des Bundes"
TEXTS = {
    "elbelotsv_2003": PILOTS + "Elbe-LV/Elbe-LV-node",
    "nokanalualotsv_2003": PILOTS + "NOK-LV/NOK-LV-node",
    "w_r_slotsv_2003": PILOTS + "WIROST-LV/WIROST-LV-node",
    "binschlotsvergv_2012": LAW + "Sonstige-Verkehrsvorschriften/Entgelte-Binnenlotsen/Entgelte-Binnenlotsen-node",
    "nordbinschhfv": LAW + "Binnenschifffahrtsrecht/SchutzhafenV/SchutzhafenV-node",
}
MONTHS = "Januar Februar März April Mai Juni Juli August September Oktober November Dezember".split()
VOID = {"br", "img", "hr", "input", "link", "meta"}


class Element:
    def __init__(self, tag: str, attrs: dict):
        self.tag, self.attrs, self.children = tag, attrs, []

    def all(self, *tags: str):
        for c in self.children:
            if isinstance(c, Element):
                if c.tag in tags:
                    yield c
                yield from c.all(*tags)

    def text(self) -> str:
        return "".join(c if isinstance(c, str) else "\n" if c.tag == "br" else c.text() for c in self.children)


class Tree(HTMLParser):
    def __init__(self, page: str):
        super().__init__(convert_charrefs=True)
        self.root = Element("root", {})
        self.open = [self.root]
        self.feed(page)

    def handle_starttag(self, tag, attrs):
        e = Element(tag, dict(attrs))
        self.open[-1].children.append(e)
        if tag not in VOID:
            self.open.append(e)

    def handle_startendtag(self, tag, attrs):
        self.open[-1].children.append(Element(tag, dict(attrs)))

    def handle_endtag(self, tag):
        if any(e.tag == tag for e in self.open[1:]):
            while self.open.pop().tag != tag:
                pass

    def handle_data(self, data):
        self.open[-1].children.append(signs(data))


def content(page: str) -> Element:
    """What stands between the navigation and the day of the last change."""
    at = page.index('id="content"')
    return Tree(page[page.index(">", at) + 1:page.index('<div class="sectionRelated"', at)]).root


def stand(page: str) -> tuple[int, int, int]:
    m = re.search(r'dateOfIssue">\s*<p>Stand: (\d+)\. (\w+) (\d{4})', page)
    return int(m[3]), MONTHS.index(m[2]) + 1, int(m[1])


def get(url: str, fetch: bool) -> Path:
    path = RAW / (url.removeprefix(LAW).split("?")[0].replace("/", "~") + ("" if ".pdf" in url else ".html"))
    if not path.exists() or fetch:
        RAW.mkdir(parents=True, exist_ok=True)
        subprocess.run(["curl", "-sfL", "-m", "60", "-A", "Mozilla/5.0", url, "-o", str(path)], check=True)
        time.sleep(1)
    return path


def pdf_of(url: str, fetch: bool) -> Path:
    """The page of a download names the file."""
    page = get(url, fetch).read_text(encoding="utf-8")
    return get(html.unescape(re.search(r'href="([^"]*\.pdf\?__blob=publicationFile[^"]*)"', page)[1]), fetch)


def tidy(runs: list[Run]) -> list[Run]:
    """Spaces as a browser shows them, none at the ends of a line, no empty lines at the ends."""
    out: list[Run] = []
    for r in runs:
        text = re.sub(r"[ \t\r\f\xa0]+", " ", r.text)
        if out and out[-1].kind == r.kind:
            out[-1].text += text
        else:
            out.append(Run(text, r.kind))
    for i, r in enumerate(out):
        r.text = re.sub(r" ?(?:\n ?)+", "\n", re.sub(r" +", " ", r.text))
        if i and out[i - 1].text.endswith(("\n", " ")):
            r.text = r.text.lstrip("\n ") if out[i - 1].text.endswith("\n") else r.text.lstrip(" ")
    out = [r for r in out if r.text]
    while out and not out[0].text.lstrip("\n "):
        out.pop(0)
    while out and not out[-1].text.rstrip("\n "):
        out.pop()
    if out:
        out[0].text, out[-1].text = out[0].text.lstrip("\n "), out[-1].text.rstrip("\n ") if len(out) > 1 else out[-1].text.strip("\n ")
    return out


class Page:
    def __init__(self, where: str):
        self.where, self.notes, self.numbers = where, [], []

    def inline(self, e, kind: str = "text") -> list[Run]:
        if isinstance(e, str):
            return [Run(e.replace("\n", " "), kind)]
        if e.tag == "br":
            return [Run("\n", kind)]
        if e.tag not in ("p", "strong", "sup", "span", "abbr", "a", "td", "th", "li"):
            self.notes.append(f"{self.where}: <{e.tag}> in a line")
        inner = {"strong": "b", "sup": "sup"}.get(e.tag, kind)
        return [r for c in e.children for r in self.inline(c, inner)]

    def items(self, e: Element) -> list[Node]:
        """A list; its numbers come from the kind of the list, as on the official page and in the PDF."""
        letters = "lowerLiteral" in e.attrs.get("class", "")
        out = []
        for i, li in enumerate(c for c in e.children if isinstance(c, Element) and c.tag == "li"):
            number = f"{chr(97 + i)}." if letters else f"{i + 1}." if e.tag == "ol" else None
            self.numbers.append(number or "")
            nodes = self.blocks(li)
            if nodes and nodes[0].kind == "paragraph" and not nodes[0].number:
                nodes[0].number = number
                nodes[0].children += nodes[1:]
                out.append(nodes[0])
            else:
                out.append(Node("paragraph", number=number, children=nodes))
        return out

    def cell(self, e: Element) -> list[Run]:
        out: list[Run] = []
        for c in e.children:
            if isinstance(c, Element) and c.tag in ("p", "ol"):
                parts = [self.inline(c)] if c.tag == "p" else \
                    [[Run(f"{i + 1}. "), *self.inline(li)] for i, li in enumerate(x for x in c.children if isinstance(x, Element))]
                if c.tag == "ol":
                    self.numbers += [f"{i + 1}." for i in range(len(parts))]
                for part in parts:
                    out += [Run("\n"), *part, Run("\n")]
            else:
                out += self.inline(c)
        return tidy(out)

    def table(self, e: Element) -> Node:
        rows, spans, heads = [], [], len([r for h in e.all("thead") for r in h.all("tr")])
        for tr in e.all("tr"):
            cells = [c for c in tr.children if isinstance(c, Element)]
            for i, c in enumerate(cells):
                if cols := (int(c.attrs.get("colspan", 1)), int(c.attrs.get("rowspan", 1))) != (1, 1):
                    spans.append([len(rows), i, int(c.attrs.get("colspan", 1)), int(c.attrs.get("rowspan", 1))])
            rows.append([self.cell(c) for c in cells])
        return Node("table", rows=rows, header_rows=heads, spans=spans)

    def blocks(self, e: Element) -> list[Node]:
        out: list[Node] = []
        line: list[Run] = []

        def close() -> None:
            if runs := tidy(line):
                out.append(Node("paragraph", runs=runs))
            line.clear()

        for c in e.children:
            if isinstance(c, str) or c.tag not in ("p", "ol", "ul", "table", "h1", "h2", "h3"):
                line.extend(self.inline(c))
                continue
            close()
            if c.tag == "p":
                line.extend(self.inline(c))
                close()
            elif c.tag == "table":
                out.append(self.table(c))
            elif c.tag in ("ol", "ul"):
                items = self.items(c)
                if out and out[-1].kind == "paragraph":
                    out[-1].children += items
                else:
                    out += items
            else:
                title = tidy([Run(r.text) for r in self.inline(Element("span", {})) + [r for x in c.children for r in self.inline(x)]])
                if title:
                    out.append(Node("heading", title=title, level=int(c.tag[1])))
        close()
        return out


def numbered(nodes: list[Node]) -> list[Node]:
    """"(1) …" and "1. …" at the beginning of a paragraph are its number."""
    for node in nodes:
        if node.kind == "paragraph" and not node.number and node.runs and node.runs[0].kind == "text" \
                and (m := re.match(r"(\(\d+[a-z]?\)|\d+\.(?:\d+)?)\s+(?=\S)", node.runs[0].text)):
            node.number, node.runs[0].text = m[1], node.runs[0].text[m.end():]
        numbered(node.children)
    return nodes


def form(pdf: Path) -> tuple[list[Node], list[str]]:
    """Anlage 2 of the three pilot regulations: a certificate to fill in, in the words of the PDF."""
    text = subprocess.run(["pdftotext", "-layout", str(pdf), "-"], capture_output=True, text=True, check=True).stdout
    flat = " ".join(text.split())
    find = lambda pattern: re.search(pattern, flat)[0]
    p = lambda *parts: Node("paragraph", runs=[Run("\n".join(parts))])
    dots = re.findall(r"\.{20,}", flat)
    left = [find("Schiffsname"), find(r"Rufzeichen/ ?IMO-Nummer"), find(r"BRZ/ ?Länge ü\. a\./ ?Breite ü\. a\."), "Name und Kontaktadresse des " + find(r"Schiffsführers/ ?Stellvertreters ?\*\*\)")]
    signed = "Unterschrift des Schiffsführers/ Stellvertreters des Schiffsführers **)"
    head = [["lfd. Nr.", "Datum der Lotsung", "Fahrstrecke", signed, "Lotse"], ["von", "nach", "Name in Druckschrift", "Unterschrift"]]
    lines = [[str(i), *[""] * 6] for i in range(1, 25)]
    cell = lambda x: [Run(x)] if x else []
    nodes = [
        Node("heading", number=find("Anlage 2"), level=2), p(find(r"\(zu den §§ [^)]*\)")),
        Node("paragraph", runs=[Run(find("Bescheinigung"), "b")]), p(find(r"[zZ]um Nachweis der .*? \*\)")), p(find(r"\(bitte in Druckschrift ausfüllen\)")),
        Node("table", rows=[[cell(a), cell(b)] for a, b in zip(left, dots)]),
        p(find(r"Ich versichere hiermit .*? verfüge\.")), p(dots[4], find("Datum, Unterschrift")),
        Node("table", rows=[[cell(c) for c in row] for row in head + lines], header_rows=2, spans=[[0, 0, 1, 2], [0, 1, 1, 2], [0, 2, 2, 1], [0, 3, 1, 2], [0, 4, 2, 1]]),
        p(find(r"Bemerkungen des Lotsen .*?Beratung\):")),
        p(find(r"\*\) Diese Bescheinigung .*? erstellen\."), find(r"Eine Ausfertigung ist zu Kontrollzwecken .*? zuzuleiten\.")), p(find(r"\*\*\) Nichtzutreffendes ist zu streichen“?")),
    ]
    words = lambda t: Counter(re.sub(r"[\s_]+", "", t))
    ours = words("".join(check.page_words(body_of(nodes))))
    twice = words("".join(x for row in head for x in row))  # the head of the table stands on both pages
    theirs = words(text)
    ours += twice
    return nodes, [] if ours == theirs else [f"{pdf.name}: lost {dict(theirs - ours)}, added {dict(ours - theirs)}"]


def body_of(nodes: list[Node]) -> str:
    return render_body(Law("x", "germany", "de", "", "consolidated", Source("", "", "", "", "", ""), body=nodes), {}, lambda run: None).split("\n", 1)[1].lstrip("\n")


def convert(ident: str, fetch: bool) -> tuple[str, list[str], str]:
    start = TEXTS[ident]
    errors: list[str] = []
    days: list[tuple] = []
    whole: list[str] = []  # the official words

    def read(url: str, level: int) -> list[Node]:
        text = get(url, fetch).read_text(encoding="utf-8")
        days.append(stand(text))
        here = content(text)
        page = Page(url.rsplit("/", 1)[1])
        base = url.rsplit("/", 1)[0] + "/"
        title = next(here.all("h1"))
        if url != start:
            whole.append(title.text())
        out: list[Node] = [] if url == start else [Node("heading", title=tidy([Run(r.text) for r in page.inline(Element("span", {})) + [r for c in title.children for r in page.inline(c)]]), level=level)]
        waiting = Element("div", {})  # what stands together: a paragraph and its list

        def settle() -> None:
            for node in page.blocks(waiting):
                if node.kind == "heading":
                    node.level = min(level + node.level - 1, 5)
                m = re.fullmatch(r"§ \d+", node.runs[0].text) if node.kind == "paragraph" and node.runs and node.runs[0].kind == "b" else None
                if m:  # "§ 1" stands above its text in the same paragraph
                    out.append(Node("heading", title=[Run(m[0])], level=1))
                    node.runs = tidy(node.runs[1:])
                out.append(node)
            waiting.children.clear()

        for c in here.children:
            if isinstance(c, str) or c is title:
                if isinstance(c, str) and c.strip():
                    errors.append(f"text outside the paragraphs: {c.strip()[:80]}")
                continue
            links = [a for a in c.all("a") if a.attrs.get("href")]
            below = next((a.attrs["href"].split("?")[0].split("#")[0] for a in links if a.attrs["href"].startswith(base) and "/mailto" not in a.attrs["href"]), None)
            if c.tag == "p" and c.text().strip().startswith("Download"):
                continue
            if c.tag == "p" and below:
                settle()
            if c.tag == "p" and below and below.endswith("-node"):
                out += read(below, level + 1 if url != start else 1)
                continue
            if c.tag == "p" and below:
                nodes, wrong = form(pdf_of(next(a.attrs["href"] for a in links), fetch))
                out += nodes
                whole.append("".join(check.page_words(body_of(nodes))))
                errors.extend(wrong)
                continue
            if c.tag == "p" and re.match(r"§ \d+[a-z]? .*\(aufgehoben\)$", c.text().strip()):  # only the list of contents names it
                settle()
                out.append(Node("heading", title=tidy(page.inline(c)), level=1))
                whole.append(c.text())
                continue
            if url == start and c.tag == "h2":
                continue  # the title once more
            whole.append(c.text())
            waiting.children.append(c)
        settle()
        errors.extend(page.notes)
        whole.extend(page.numbers)
        return out

    nodes = numbered(read(start, 1))
    for i, node in enumerate(x for x in nodes if x.kind == "heading"):
        node.anchor = f"abschnitt-{i + 1}"
    body = body_of(nodes)
    # Every word against the PDF, whose head of the page and list of contents are its own.
    first = get(start, fetch).read_text(encoding="utf-8")
    pdf = pdf_of(re.findall(r'FTpdf" href="([^"]+)"', first)[-1], fetch)
    printed = subprocess.run(["pdftotext", "-raw", str(pdf), "-"], capture_output=True, text=True, check=True).stdout
    printed = re.sub(r"(?m)^(?:Stand: \d.*\n© .*\n)?\f?Sie sind hier:\nELWIS .*\n(?:(?:Elbe|NOK|WIROST)-LV.*\n)?", "", printed)  # between two pages
    plain = lambda t: re.sub(r"[\W_]+", "", t).lower()
    theirs = plain(re.sub(r"(\w)-\n(?=[a-zäöü])", r"\1", printed))
    words = set(re.findall(r"\w+", printed))
    for line in body.split("\n"):
        parts = [x for x in re.split(r"</t[dh]>|(?<!\\)\|", line)] if re.match(r"\s*(?:<table>|\|)", line) else [line]
        for part in parts:  # cell by cell: the PDF breaks the lines of a cell among those of its neighbours
            mine = check.page_words(part)
            if plain(" ".join(mine)) not in theirs and (len(parts) == 1 or [x for x in re.findall(r"\w+", " ".join(mine)) if x not in words and plain(x) not in theirs]):
                errors.append(f"not in the PDF: {' '.join(mine)[:300]}")
    # And every sign of the pages is on ours.
    count = lambda t: Counter(re.sub(r"\s+", "", t))
    ours, want = count("".join(check.page_words(body))), count("".join(whole))
    if ours != want:
        errors.append(f"lost {dict(want - ours)}, added {dict(ours - want)}")
    y, m, d = max(days)
    return body, errors, f"{d}. {MONTHS[m - 1]} {y}"


def fill(ident: str, body: str, day: str) -> None:
    path = ROOT / "regulations/germany" / f"{ident}.md"
    head, page = path.read_text(encoding="utf-8").removeprefix("---\n").split("\n---\n", 1)
    lines = [x for x in head.split("\n") if not re.match(r"missing_text:|wording_\w+:", x)]
    at = next(i for i, x in enumerate(lines) if x.startswith("text_version:"))
    lines[at] = 'text_version: "consolidated"'
    lines[at + 1:at + 1] = [f"{k}: {json.dumps(v, ensure_ascii=False)}" for k, v in (("wording_as_of", day), ("wording_source_name", NAME), ("wording_source_url", TEXTS[ident]))]
    notes = "\n## Hinweise der Quelle "
    tail = notes + page.split(notes, 1)[1] if notes in page else ""
    path.write_text("---\n" + "\n".join(lines) + f"\n---\n{page.split(chr(10), 1)[0]}\n\n{body.rstrip()}\n{tail}", encoding="utf-8", newline="\n")


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--fetch", action="store_true", help="load the pages again")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--show", action="store_true")
    args = parser.parse_args()
    bad = 0
    for ident in TEXTS:
        body, errors, day = convert(ident, args.fetch)
        print("FAIL" if errors else "ok", ident, day, len(body), "|", "; ".join(errors[:12])[:1500])
        if args.show:
            print(body)
        if errors:
            bad += 1
        elif not args.dry_run:
            fill(ident, body, day)
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
