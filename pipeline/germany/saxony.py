#!/usr/bin/env python3
"""Law of Saxony: the pages of REVOSax -> Markdown. Run by states_convert.py.

https://www.revosax.sachsen.de/vorschrift/<id> shows one law in <article id="lesetext">.
A tag that is not known here is an error, and every letter of the source must be on the page.
"""
from __future__ import annotations

import copy
import re
import sys
from collections import Counter
from pathlib import Path

from lxml import html as lxml_html

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "pipeline"))

from common.law_markdown import render_body  # noqa: E402
from common.law_model import Law, Node, Run, Source, flatten  # noqa: E402
from germany import check  # noqa: E402
from germany.orders import letters  # noqa: E402

SITE = "https://www.revosax.sachsen.de"
SPACE = re.compile(r"\s+")
# "<abgebendes Land>" in a text is meant as words, but looks like a tag.
TAGS = "a abbr acronym address area big blink cite code figcaption figure ins kbd map picture pre samp source strike var wbr article aside b base blockquote body br button caption center col colgroup dd del dfn div dl dt em fieldset font footer form h1 h2 h3 h4 h5 h6 head header hr html i iframe img input ins label legend li link main meta nav noscript object ol optgroup option p param q s script section select small span strike strong style sub sup svg path g table tbody td textarea tfoot th thead title tr tt u ul"
WORDS = re.compile(rf"<(?=/?[A-Za-zÄÖÜäöü])(?!/?(?:{'|'.join(TAGS.split())})(?![\wäöüß.-]))")
PICTURES = "/img/germany/sachsen"
INLINE = {"abbr", "acronym", "big", "cite", "small", "span", "strong", "b", "em", "i", "u"}
GROUPS = {"blockquote", "center", "header", "section", "div", "nav", "footer"}
HEADS = {"h2", "h3", "h4", "h5", "h6"}
MONTHS = "Januar Februar März April Mai Juni Juli August September Oktober November Dezember".split()


def squeeze(text: str) -> str:
    return SPACE.sub(" ", text).strip()


def day(text: str) -> str | None:
    m = re.search(rf"(\d+)\. ?({'|'.join(MONTHS)}) ?(\d{{4}})", squeeze(text))
    return f"{m[3]}-{MONTHS.index(m[2]) + 1:02}-{int(m[1]):02}" if m else None


def plain(address: str) -> str:
    """An address without the signs that would end it in Markdown."""
    return re.sub(r"\s+", "%20", address.strip()).replace("(", "%28").replace(")", "%29")


class Page:
    folder = PICTURES

    @staticmethod
    def link(href: str) -> str | None:  # to another law, on the official site
        return SITE + plain(href) if href.startswith("/") else None

    @staticmethod
    def picture(address: str) -> str | None:
        m = re.search(r"(?:GetAttachment\.link\?id=|/attachments/)(\d+)(?:\.\w+)?$", address)
        return m and m[1]

    def __init__(self, article):
        self.unknown: Counter = Counter()
        self.nodes: list[Node] = []
        self.pictures: list[str] = []
        self.numbers: list[str] = []  # of lists that a browser numbers: not in the words of the source
        for y in article.xpath(".//tbody/small | .//thead/small | .//table/small"):  # around rows, for smaller print
            y.drop_tag()
        for y in article.xpath(".//table[not(.//tr) and not(normalize-space()) and not(.//img)]"):  # nothing in it
            y.drop_tree()
        self.tidy(article)
        self.walk(article, 0)

    def inline(self, x, whole: bool = True) -> list[Run]:
        """whole: a paragraph, whose first and last spaces do not count."""
        out = [Run(SPACE.sub(" ", x.text or ""))]
        for y in x:
            if not isinstance(y.tag, str):  # a comment
                pass
            elif y.tag == "br":
                out.append(Run("\n"))
            elif y.tag in ("sup", "sub"):
                if re.match(r"\s", y.text_content()):  # also a sign that holds nothing but a space
                    out.append(Run(" "))
                out.append(Run(squeeze(y.text_content()), y.tag))
                if len(y) and y[-1].tag == "br" and not (y[-1].tail or "").strip():  # a line that ends in it
                    out.append(Run("\n"))
                elif re.search(r"\S\s+$", y.text_content()):
                    out.append(Run(" "))
            elif y.tag == "a":
                inner, href = self.inline(y, False), y.get("href") or ""
                if (goal := self.link(href)) and not any(z.tag == "a" for z in y.iterancestors()):
                    out.append(Run("", "link", url=goal, runs=inner))
                else:
                    out += inner
            elif y.tag in ("s", "strike", "del"):
                out.append(Run("", "struck", runs=self.inline(y, False)))
            elif y.tag in INLINE:
                out += self.inline(y, False)
            elif y.tag == "img" and (name := self.picture(y.get("src") or "")):
                self.pictures.append(y.get("src"))
                out.append(Run(y.get("title") or y.get("alt") or "Abbildung", "image", url=f"{self.folder}/{name}"))
            elif y.tag in HEADS or y.tag == "p":  # misplaced in the source: a line of its own
                out += [Run("\n"), *self.inline(y), Run("\n")]
            elif y.tag == "hr":
                pass
            else:
                self.unknown[y.tag] += 1
                out += self.inline(y, False)
            out.append(Run(SPACE.sub(" ", y.tail or "")))
        return self.trim(out) if whole else [r for r in out if r.text or r.runs]

    @staticmethod
    def trim(runs: list[Run]) -> list[Run]:
        def blank(r: Run) -> bool:
            return r.kind == "text" and not r.text.strip() and not r.runs
        while runs and blank(runs[0]):
            runs = runs[1:]
        while runs and blank(runs[-1]):
            runs = runs[:-1]
        if runs and runs[0].kind == "text":
            runs[0] = Run(runs[0].text.lstrip())
        if runs and runs[-1].kind == "text":
            runs[-1] = Run(runs[-1].text.rstrip())
        return [r for r in runs if r.text or r.runs]

    def one_line(self, runs: list[Run]) -> list[Run]:
        out: list[Run] = []
        for r in runs:
            if r.kind == "text" and out and out[-1].kind == "text":
                out[-1] = Run(SPACE.sub(" ", out[-1].text + r.text))
            else:
                out.append(Run(SPACE.sub(" ", r.text)) if r.kind == "text" else r)
        return self.trim(out)

    def paragraph(self, x) -> list[Node]:
        runs = self.inline(x)
        if not runs:
            return []
        number = None
        if runs[0].kind == "text" and (m := re.match(r"(\(\d+[a-z]?\)) ?", runs[0].text)):
            number, runs[0] = m[1], Run(runs[0].text[m.end():])
        return [Node("paragraph", number=number, runs=[r for r in runs if r.text or r.runs])]

    def blocks(self, x) -> list[Node]:
        """What stands in a list entry or a cell: words, paragraphs, lists and tables."""
        out: list[Node] = []
        line = lxml_html.Element("p")
        line.text = x.text

        def close() -> None:
            nonlocal line
            out.extend(self.paragraph(line))
            line = lxml_html.Element("p")

        for y in list(x):
            tail = y.tail
            if y.tag in ("p", "dl", "ul", "ol", "table", "div", "dd", "blockquote", *HEADS) or y.tag in INLINE and y.find(".//table") is not None:
                close()
                self.add(out, y)
                line.text = tail
            else:
                line.append(y)  # with its tail
        close()
        return out

    def add(self, out: list[Node], y) -> None:
        if y.tag == "p" or y.tag in HEADS:
            out += self.paragraph(y)
        elif y.tag in ("div", "dd", "blockquote") or y.tag in INLINE:
            out += self.blocks(y)
        elif y.tag == "table":
            out += self.table(y)
        else:
            items = self.items(y)
            # A list belongs to the paragraph before it; after an entry of a list it goes on with that list.
            goes_on = out and out[-1].number and (out[-1].number[0] != "(" or items and (items[0].number or "").startswith("("))
            if out and out[-1].kind == "paragraph" and not goes_on:
                out[-1].children += items
            else:
                out += items

    def items(self, x) -> list[Node]:
        """A list. In <dl> the source sets it in columns: a sign in column 2 belongs to the last sign in column 1."""
        out: list[Node] = []
        if x.tag != "dl":
            for k, y in enumerate(y for y in x if y.tag == "li" or isinstance(y.tag, str)):
                if y.tag != "li":
                    out += self.blocks(y)
                    continue
                number = f"{k + 1}." if x.tag == "ol" else None
                if number:
                    self.numbers.append(number)
                out.append(self.entry(number, self.blocks(y)))
            return out
        above: list[tuple[int, Node]] = []  # the entries that are open, with their columns
        marks: list[tuple[int, str]] = []

        def put(node: Node, column: int) -> None:
            while above and above[-1][0] >= column:
                above.pop()
            (above[-1][1].children if above else out).append(node)

        def close(inner: list[Node]) -> None:
            nonlocal marks
            if not marks:
                for node in inner:  # goes on with what stands above it
                    put(node, 99 if above else 1)
                return
            for k, (column, mark) in enumerate(marks):
                node = self.entry(mark, inner if k == len(marks) - 1 else [])
                put(node, column)
                above.append((column, node))
            marks = []

        column = 0
        for y in x:
            if not isinstance(y.tag, str):
                continue
            if y.tag not in ("dt", "dd"):
                line = lxml_html.Element("div")
                line.append(copy.deepcopy(y))
                close(self.blocks(line))
                continue
            if y.tag == "dt":
                if marks:
                    close([])
                column = 0
            column += 1
            if y.tag == "dt" or re.fullmatch(r"td_\d+", y.get("class") or ""):
                if mark := squeeze(y.text_content()):
                    marks.append((column, mark))
            else:
                close(self.blocks(y))
        if marks:
            close([])
        return out

    @staticmethod
    def entry(number: str | None, inner: list[Node]) -> Node:
        first = inner.pop(0) if inner and inner[0].kind == "paragraph" and not inner[0].number else Node("paragraph")
        return Node("paragraph", number=number, runs=first.runs, children=first.children + inner)

    def cell(self, x) -> list[Run]:
        out: list[Run] = []

        def add(nodes: list[Node]) -> None:
            for n in nodes:
                if n.kind == "table":
                    out.append(Run("", "table", table=n))
                    continue
                runs = ([Run(n.number + " ")] if n.number else []) + n.runs
                out.extend(([Run("\n")] if out and runs else []) + runs)
                add(n.children)

        add(self.blocks(x))
        return out

    def table(self, x) -> list[Node]:
        node, out = Node("table"), []
        for y in x:
            if y.tag == "caption":
                out += self.paragraph(y)
            elif y.tag not in ("colgroup", "br", "thead", "tbody", "tfoot", "tr", "td", "th"):
                self.unknown[f"table/{y.tag}"] += 1
        rows: list = []
        for y in x:
            for z in y if y.tag in ("thead", "tbody", "tfoot") else [y]:
                if z.tag == "tr":
                    rows.append(z)
                elif z.tag in ("td", "th"):  # a cell without its row
                    if not rows or not isinstance(rows[-1], list):
                        rows.append([])
                    rows[-1] = [*rows[-1], z]
            if y.tag == "thead" and x.find("thead") is y:
                node.header_rows = len(rows)
        for i, row in enumerate(rows):
            cells = [z for z in row if z.tag in ("td", "th", "table")]  # a table right in a row counts as a cell
            node.rows.append([[Run("", "table", table=n) if n.kind == "table" else Run(flatten(n.runs)) for n in self.table(z)] if z.tag == "table" else self.cell(z) for z in cells])
            for k, z in enumerate(cells):
                across, down = (int((re.match(r"\s*(\d+)", z.get(k) or "") or [0, 1])[1]) for k in ("colspan", "rowspan"))  # "3;" is 3 to a browser
                if across > 1 or down > 1:
                    node.spans.append([i, k, across, down])
        return out + [node]

    def heading(self, x, level: int) -> None:
        runs = self.inline(x)
        first = runs[0].text if runs and runs[0].kind == "text" else ""
        if m := re.match(r"((?:§|Art\.|Artikel) ?\d+ ?[a-z]?)\s*$", first):
            title = self.one_line(runs[1:])
            self.nodes.append(Node("section", number=m[1], title=title))
        else:
            self.nodes.append(Node("heading", level=max(level, 1), title=self.one_line(runs)))

    @staticmethod
    def tidy(x) -> None:
        """Words that stand loose in a list become a paragraph in it."""
        for y in list(x.iter("dl", "ol", "ul")):
            for z in list(y):
                if isinstance(z.tag, str) and (z.tail or "").strip():
                    line = lxml_html.Element("p")
                    line.text, z.tail = z.tail, None
                    z.addnext(line)

    @staticmethod
    def lists(x) -> list:
        """The elements of a group. Entries of a list without the list around them get one."""
        out = []
        for y in list(x):
            if y.tag in ("dt", "dd"):
                if not out or out[-1].get("data-made") is None:
                    out.append(lxml_html.Element("dl", {"data-made": ""}))
                out[-1].append(y)
            else:
                out.append(y)
        return out

    def walk(self, x, level: int) -> None:
        def words(text: str | None) -> None:  # words that stand in no paragraph
            if (text or "").strip():
                line = lxml_html.Element("p")
                line.text = text
                put(line)

        def put(y) -> None:
            last = self.nodes[-1] if self.nodes else None
            self.add(last.children if last is not None and last.kind == "section" else self.nodes, y)

        words(x.text)
        apart = False  # whether a space stands before the element
        for y in self.lists(x):
            if not isinstance(y.tag, str):
                continue
            if y.tag in GROUPS or (y.tag in HEADS or y.tag in INLINE) and (y.find(".//dl") is not None or y.find(".//table") is not None):  # a heading that was never closed
                self.walk(y, int(y.get("data-level") or level or 1))
            elif y.tag in HEADS and "rechtsbereinigt" in (y.get("class") or ""):  # which changes are worked in
                put(y)
            elif y.tag in HEADS:
                self.heading(y, level)
            elif y.tag in ("p", "dl", "ul", "ol", "table"):
                put(y)
            elif y.tag in ("br", "hr"):
                pass
            elif y.tag == "a" and y.get("class") == "fussnote_link" and self.nodes and self.nodes[-1].title and not self.nodes[-1].children:  # the sign of a note right after its heading
                self.nodes[-1].title += [Run(" ")] * apart + [Run(squeeze(y.text_content()), "sup")]
            elif y.tag == "sup" and self.nodes and self.nodes[-1].title and not self.nodes[-1].children:  # between two such signs
                self.nodes[-1].title.append(Run(squeeze(y.text_content()), "sup"))
                self.nodes[-1].title.append(Run(" "))
            elif y.tag in INLINE or y.tag in ("sup", "sub", "a", "img"):
                line = lxml_html.Element("p")
                line.append(copy.deepcopy(y))
                line[0].tail = None
                put(line)
            else:
                self.unknown[y.tag] += 1
            words(y.tail)
            apart = bool(y.tail) and not y.tail.strip()


BLOCKS = {"p", "dl", "dt", "dd", "ul", "ol", "li", "table", "tr", "td", "th", "caption", "br", *GROUPS, *HEADS}


def printed(x) -> str:
    """The words of the source in their order, blocks apart from each other."""
    out = []

    def read(e) -> None:
        apart = " " if e.tag in BLOCKS else ""
        out.append(apart + (e.text or "" if isinstance(e.tag, str) else ""))
        for k, y in enumerate(e):
            if e.tag == "ol" and y.tag == "li":
                out.append(f" {k + 1}. ")
            read(y)
            out.append(y.tail or "")
        out.append(apart)

    read(x)
    return "".join(out)


def convert(path: Path) -> tuple[str, dict, str, list[str], dict]:
    text = re.sub(r'<link\?stid=(\d+)"', r'<a href="/Text.link?stid=\1"', path.read_text(encoding="utf-8"))  # a slip of the source
    root = lxml_html.fromstring(WORDS.sub("&lt;", text))
    article = root.find('.//article[@id="lesetext"]')
    if article is None:
        return path.stem, {"title": squeeze(root.xpath('string(//h1[@id="page-title"])'))}, "", ["no text on the page"], {}
    heading = article_head(root)
    # What belongs to the site. An article that was never closed also holds the boxes beside it.
    for x in article.xpath('.//a[contains(@class, "link-scroll-to-top")] | .//div[@class="box"] | .//aside'):
        if x.getparent() is not None:
            x.drop_tree()
    source = letters(article.text_content())  # before the page is taken apart
    words = printed(article)
    title = squeeze(root.xpath('string(//h1[@id="page-title"])'))
    ident = (root.xpath('string(//link[@rel="canonical"]/@href)') or path.stem).rsplit("/", 1)[-1]
    cite = squeeze(root.xpath('string(//p[@class="vollzitat"])')).removeprefix("Vollzitat: ")
    since = squeeze(root.xpath('string(//div[@class="box"][div[contains(.,"Gültigkeitszeitraum")]]/div[@class="box-body"])'))
    page = Page(article)
    law = Law(ident, "germany", "de", title, "consolidated", Source("", "", "", "", "", ""), body=page.nodes)
    body = render_body(law, {}, lambda run: run.url)
    source += letters("".join(page.numbers))
    ours = letters("".join(check.page_words(body.split("\n", 1)[1])))
    errors = [f"unknown tags {dict(page.unknown)}"] if page.unknown else []
    if source != ours:
        errors.append(f"letters lost {dict((source - ours).most_common(9))}, added {dict((ours - source).most_common(9))}")
    else:
        errors += check.joined(words, body.split("\n", 1)[1])
    place = squeeze(root.xpath('string(//div[@class="box"][div[contains(.,"Fundstelle")]]/div[@class="box-body"])'))
    number = re.search(r"Fsn-Nr\.: ?(\S+)", place)
    ended = re.search(r"außer Kraft mit Ablauf des: ?(.+)", since)
    until = re.search(r"gültig bis: ?(.+)", since)
    fields = {
        "title": title, "publication_date": day(cite), "this_version_from": day(since.split("Vorschrift")[0].split("gültig bis")[0]), "status": cite,
        "classification": number[1] if number else None, "gazette": place.split(" ")[0] if place else None, "heading": heading,
        "last_day": day(ended[1]) if ended else None, "version_until": day(until[1]) if until else None,
    }
    return ident, fields, body, errors, {"files": page.pictures}


def article_head(root) -> str:
    head = root.find('.//article[@id="lesetext"]/header')
    return squeeze(head.text_content())[:300] if head is not None else ""
