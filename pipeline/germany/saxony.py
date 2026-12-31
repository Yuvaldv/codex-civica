#!/usr/bin/env python3
"""Law of Saxony: the pages of REVOSax -> Markdown. So far for the sample only.

  python pipeline/germany/saxony.py --html FILE [--html FILE] --out FOLDER

https://www.revosax.sachsen.de/vorschrift/<id> shows one law in <article id="lesetext">.
A tag that is not known here is an error, and every letter of the source must be on the page.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

from lxml import html as lxml_html

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "pipeline"))

from common.frontmatter import render_frontmatter  # noqa: E402
from common.law_markdown import render_body  # noqa: E402
from common.law_model import Law, Node, Run, Source  # noqa: E402
from germany import check  # noqa: E402
from germany.orders import letters  # noqa: E402

SITE = "https://www.revosax.sachsen.de"
SPACE = re.compile(r"\s+")
INLINE = {"span", "strong", "b", "em", "i", "u"}
GROUPS = {"header", "section", "div", "nav", "footer"}
HEADS = {"h2", "h3", "h4", "h5", "h6"}
MONTHS = "Januar Februar März April Mai Juni Juli August September Oktober November Dezember".split()


def squeeze(text: str) -> str:
    return SPACE.sub(" ", text).strip()


def day(text: str) -> str | None:
    m = re.search(rf"(\d+)\. ?({'|'.join(MONTHS)}) ?(\d{{4}})", squeeze(text))
    return f"{m[3]}-{MONTHS.index(m[2]) + 1:02}-{int(m[1]):02}" if m else None


class Page:
    def __init__(self, article):
        self.unknown: Counter = Counter()
        self.nodes: list[Node] = []
        self.walk(article, 0)

    def inline(self, x) -> list[Run]:
        out = [Run(SPACE.sub(" ", x.text or ""))]
        for y in x:
            if not isinstance(y.tag, str):  # a comment
                pass
            elif y.tag == "br":
                out.append(Run("\n"))
            elif y.tag in ("sup", "sub"):
                out.append(Run(squeeze(y.text_content()), y.tag))
            elif y.tag == "a":
                inner, href = self.inline(y), y.get("href") or ""
                if href.startswith("/"):  # to another law, on the official site
                    out.append(Run("", "link", url=SITE + href, runs=inner))
                else:
                    out += inner
            elif y.tag in INLINE:
                out += self.inline(y)
            else:
                self.unknown[y.tag] += 1
                out += self.inline(y)
            out.append(Run(SPACE.sub(" ", y.tail or "")))
        return self.trim(out)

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
            if y.tag in ("p", "dl", "ul", "ol", "table", "div"):
                close()
                self.add(out, y)
                line.text = tail
            else:
                line.append(y)  # with its tail
        close()
        return out

    def add(self, out: list[Node], y) -> None:
        if y.tag == "p":
            out += self.paragraph(y)
        elif y.tag == "div":
            out += self.blocks(y)
        elif y.tag == "table":
            out += self.table(y)
        else:
            items = self.items(y)
            if out and out[-1].kind == "paragraph":  # a list belongs to the paragraph before it
                out[-1].children += items
            else:
                out += items

    def items(self, x) -> list[Node]:
        out: list[Node] = []
        mark = None
        for k, y in enumerate(y for y in x if isinstance(y.tag, str)):
            if y.tag == "dt":
                if mark:
                    out.append(Node("paragraph", number=mark))
                mark = squeeze(y.text_content())
            elif y.tag in ("dd", "li"):
                inner = self.blocks(y)
                number = mark if y.tag == "dd" else f"{k + 1}." if x.tag == "ol" else None
                first = inner.pop(0) if inner and inner[0].kind == "paragraph" and not inner[0].number else Node("paragraph")
                node = Node("paragraph", number=number or None, runs=first.runs, children=first.children + inner)
                if node.number or node.runs or y.tag == "li":
                    out.append(node)
                else:
                    out += node.children
                mark = None
            else:
                self.unknown[f"{x.tag}/{y.tag}"] += 1
        return out + ([Node("paragraph", number=mark)] if mark else [])

    def cell(self, x) -> list[Run]:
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

    def table(self, x) -> list[Node]:
        node, out = Node("table"), []
        head = x.find("thead")
        node.header_rows = len(head.findall("tr")) if head is not None else 0
        for y in x:
            if y.tag == "caption":
                out += self.paragraph(y)
            elif y.tag not in ("colgroup", "thead", "tbody", "tfoot", "tr"):
                self.unknown[f"table/{y.tag}"] += 1
        for i, row in enumerate(x.iter("tr")):
            cells = [z for z in row if z.tag in ("td", "th")]
            node.rows.append([self.cell(z) for z in cells])
            for k, z in enumerate(cells):
                across, down = int(z.get("colspan") or 1), int(z.get("rowspan") or 1)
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

    def walk(self, x, level: int) -> None:
        for y in list(x):
            if not isinstance(y.tag, str):
                continue
            if y.tag in GROUPS:
                self.walk(y, int(y.get("data-level") or level or 1))
            elif y.tag in HEADS:
                self.heading(y, level)
            elif y.tag in ("p", "dl", "ul", "ol", "table"):
                last = self.nodes[-1] if self.nodes else None
                self.add(last.children if last is not None and last.kind == "section" else self.nodes, y)
            elif y.tag == "a" and y.get("class") == "fussnote_link" and self.nodes and self.nodes[-1].title:  # the sign of a note right after its heading
                self.nodes[-1].title += [Run(squeeze(y.text_content()), "sup")]
            else:
                self.unknown[y.tag] += 1
            if (y.tail or "").strip():
                self.unknown["words between the paragraphs"] += 1


def convert(path: Path) -> tuple[str, str, list[str]]:
    root = lxml_html.fromstring(path.read_text(encoding="utf-8"))
    article = root.find('.//article[@id="lesetext"]')
    if article is None:
        return path.stem, "", ["no text on the page"]
    source = letters(article.text_content())
    title = squeeze(root.xpath('string(//h1[@id="page-title"])'))
    ident = (root.xpath('string(//link[@rel="canonical"]/@href)') or path.stem).rsplit("/", 1)[-1]
    cite = squeeze(root.xpath('string(//p[@class="vollzitat"])')).removeprefix("Vollzitat: ")
    since = squeeze(root.xpath('string(//div[@class="box"][div[contains(.,"Gültigkeitszeitraum")]]/div[@class="box-body"])'))
    page = Page(article)
    law = Law(ident, "germany", "de", title, "consolidated", Source("", "", "", "", "", ""), body=page.nodes)
    body = render_body(law, {}, lambda run: run.url)
    ours = letters("".join(check.page_words(body.split("\n", 1)[1])))
    errors = [f"unknown tags {dict(page.unknown)}"] if page.unknown else []
    if source != ours:
        errors.append(f"letters lost {dict((source - ours).most_common(9))}, added {dict((ours - source).most_common(9))}")
    fields = {
        "title": title, "state": "Sachsen", "publication_date": day(cite), "this_version_from": day(since), "status": cite,
        "text_version": "consolidated", "source_name": "REVOSax (Sächsische Staatskanzlei)", "source_url": f"{SITE}/vorschrift/{ident}",
        "generated_by": "pipeline/germany/saxony.py",
    }
    return ident, render_frontmatter([f"{k}: {json.dumps(v, ensure_ascii=False)}" for k, v in fields.items() if v]) + body, errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--html", action="append", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    bad = 0
    for path in args.html:
        ident, page, errors = convert(path)
        bad += bool(errors)
        if not errors:
            (args.out / f"{ident}.md").write_text(page, encoding="utf-8", newline="\n")
        print("FAIL" if errors else "ok", ident, len(page), "; ".join(errors)[:500])
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
