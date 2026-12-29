#!/usr/bin/env python3
"""Administrative guidelines (Verwaltungsvorschriften) of the federal ministries: HTML of the official portal -> Markdown.

  python pipeline/germany/fetch_guidelines.py         first: what is new
  python pipeline/germany/guidelines.py [--dry-run] [--id 14022012_d322147035]

The portal has no structure below the paragraph: a heading is a short line that is bold as a whole and is centred or
starts with a number. Annexes that are pages stand at the end of the text; annexes that are PDF files are links.
"""
from __future__ import annotations

import argparse
import datetime
import json
import re
import shutil
import sys
from concurrent.futures import ProcessPoolExecutor
from html import unescape
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "pipeline"))

from common.frontmatter import render_frontmatter  # noqa: E402
from common.law_markdown import render_body  # noqa: E402
from common.law_model import Law, Node, Run, Source, flatten  # noqa: E402
from germany import check  # noqa: E402
from germany.fetch_guidelines import BASE, RAW  # noqa: E402

OUT = ROOT / "guidelines/germany"
PICTURES = "/img/germany/guidelines"
NAME = "Verwaltungsvorschriften im Internet (Bundesregierung und juris GmbH)"
VOID = {"br", "wbr", "img", "col", "hr", "meta", "link", "input"}
BLOCK = {"p", "div", "dl", "dt", "dd", "table", "tbody", "thead", "tr", "td", "th", "h1", "h2", "h3", "h4", "h5", "h6", "ul", "ol", "li", "hr"}
ORDER = ("note", "struck", "b", "u", "i", "sup", "sub")
NUMBERED = re.compile(r"(?:§+\s*\d|\d+(?:\.\d+)*[.)]?\s|[IVX]+\.?\s|[A-Z][.)]\s|(?:Anlage|Anhang|Abschnitt|Teil|Kapitel|Artikel|Muster)\b)")


class Tree(HTMLParser):
    """The page as nested [tag, attributes, children]."""

    def __init__(self, html: str):
        super().__init__(convert_charrefs=True)
        self.root = ["root", {}, []]
        self.open = [self.root]
        self.feed(html)
        self.close()

    def handle_starttag(self, tag, attrs):
        node = [tag, dict(attrs), []]
        self.open[-1][2].append(node)
        if tag not in VOID:
            self.open.append(node)

    def handle_startendtag(self, tag, attrs):
        self.open[-1][2].append([tag, dict(attrs), []])

    def handle_endtag(self, tag):
        if any(n[0] == tag for n in self.open[1:]):
            while self.open.pop()[0] != tag:
                pass

    def handle_data(self, data):
        self.open[-1][2].append(data)


def content(raw: bytes) -> str:
    """The text of a page of the portal, without its frame."""
    html = raw.decode("cp1252", "replace")
    start, end = html.find('<div id="paddingLR12">'), html.find('<div id="fusszeile"')
    if start < 0:
        raise ValueError("no text on the page")
    html = html[start:end if end > 0 else html.find("</body")]
    return re.sub(r"<p><linkanzeigen>.*?</linkanzeigen></p>", "", html, flags=re.S)  # "Zum Hauptdokument"


def has_block(node) -> bool:
    return not isinstance(node, str) and (node[0] in BLOCK or any(has_block(c) for c in node[2]))


def indent_of(node) -> int:
    m = re.search(r"\bez(\d+)\b", node[1].get("class") or "")
    return int(m[1]) if m else 0


class Page:
    def __init__(self, html: str, prefix: str, places: dict[str, str]):
        self.prefix, self.places = prefix, places  # places: page of an annex -> its anchor here
        self.names = set(re.findall(r'<a [^>]*?name="([^"]+)"', html))
        self.pictures: set[str] = set()
        self.lost = 0
        self.files: list[str] = []
        self.waiting: str | None = None  # an anchor that stands before the next block
        self.same: dict[str, str] = {}
        self.tree = Tree(html).root

    def place(self, name: str) -> None:
        """A place that links lead to: it goes to the next block. Of two in one spot, the second leads to the first."""
        if self.waiting:
            self.same[self.prefix + name] = self.waiting
        else:
            self.waiting = self.prefix + name

    # ── inline ──
    def tokens(self, node, flags: frozenset, link, out: list) -> None:
        if isinstance(node, str):
            out.append((node, flags, link))
            return
        tag, attrs, children = node
        style = (attrs.get("style") or "").replace(" ", "")
        if tag == "br":
            out.append(("\n", frozenset(), None))
            return
        if tag == "img":
            if not (RAW / "files" / unescape(attrs["src"])).exists():  # the portal itself lacks two
                out.append(("[Abbildung in der Quelle nicht abrufbar]", frozenset({"note"}), None))
                self.lost += 1
                return
            self.pictures.add(attrs["src"])
            out.append((attrs["src"], "image", None))
            return
        if tag == "table":
            out.append((self.table(node), "table", None))
            return
        if tag == "a" and attrs.get("name") and not attrs["name"].startswith("fna"):
            self.place(attrs["name"])
        flags = set(flags)
        for names, flag in ((("strong", "b"), "b"), (("em", "i"), "i"), (("u",), "u"), (("sup",), "sup"), (("sub",), "sub"), (("s", "strike", "del"), "struck")):
            if tag in names or tag in ("h3", "h4", "h5", "h6") and flag == "b":
                flags.add(flag)
        for test, flag in (("font-weight:bold", "b"), ("font-style:italic", "i"), ("text-decoration:underline", "u"), ("line-through", "struck")):
            if test in style:
                flags.add(flag)
        flags -= {"b"} if "font-weight:normal" in style else set()
        flags -= {"i"} if "font-style:normal" in style else set()
        if tag == "a" and attrs.get("href") and not (attrs["href"].startswith("#fna")):
            link = self.target(attrs["href"]) or link
        apart = tag in BLOCK
        if apart and out:
            out.append(("\n", frozenset(), None))
        for child in children:
            self.tokens(child, frozenset(flags), link, out)
        if tag == "dt":
            out.append((" ", frozenset(), None))
        elif apart:
            out.append(("\n", frozenset(), None))

    def target(self, href: str) -> tuple[str, str] | None:
        href = unescape(href).strip()
        if href.startswith("#"):
            return ("section", self.prefix + href[1:]) if href[1:] in self.names else None
        file = href.split("#")[0].removeprefix("./")
        if file in self.places:
            return "section", self.places[file]
        if re.match(r"https?://", href):
            return "url", href.replace(" ", "%20").replace("(", "%28").replace(")", "%29")
        if re.fullmatch(r"[\w./ -]+\.(?:pdf|html?)", file, re.I) and ".." not in file:
            if file.lower().endswith(".pdf") and file not in self.files:
                self.files.append(file)
            return "url", BASE + file.replace(" ", "%20")
        return None

    @staticmethod
    def runs(tokens: list) -> list[Run]:
        # White space as a browser shows it.
        clean, last = [], "\n"
        for text, flags, link in tokens:
            if flags in ("image", "table"):
                clean.append([text, flags, link])
                last = "x"
                continue
            if text != "\n":
                text = re.sub(r"\s+", " ", text)
                if last in " \n":
                    text = text.lstrip()
            elif last == "\n":
                continue
            elif clean and isinstance(clean[-1][0], str) and clean[-1][1] not in ("image", "table"):
                clean[-1][0] = clean[-1][0].rstrip(" ")
            if text:
                clean.append([text, flags, link])
                last = text[-1]
        while clean and clean[-1][1] not in ("image", "table") and not clean[-1][0].strip():
            clean.pop()
        out: list[Run] = []
        merged: list = []
        for text, flags, link in clean:
            if merged and merged[-1][1:] == [flags, link] and flags not in ("image", "table"):
                merged[-1][0] += text
            else:
                merged.append([text, flags, link])
        for text, flags, link in merged:
            if flags == "image":
                out.append(Run("Abbildung", kind="image", url=f"{PICTURES}/{text}"))
                continue
            if flags == "table":
                out.append(Run(kind="table", table=text))
                continue
            run = Run(text)
            for kind in reversed(ORDER):
                if kind in flags and text.strip():
                    run = Run(kind=kind, runs=[run])
            if link:
                run = Run(kind="link", runs=[run], **{link[0]: link[1]})
            out.append(run)
        return out

    def inline(self, nodes, flags=frozenset()) -> list[Run]:
        out: list = []
        for node in nodes:
            self.tokens(node, flags, None, out)
        return self.runs(out)

    # ── tables ──
    def rows(self, node):
        for child in node[2]:
            if isinstance(child, str):
                continue
            if child[0] == "tr":
                yield [c for c in child[2] if not isinstance(c, str) and c[0] in ("td", "th")]
            elif child[0] in ("tbody", "thead", "tfoot"):
                yield from self.rows(child)

    def table(self, node) -> Node:
        table = Node("table")
        for cells in self.rows(node):
            row = []
            for cell in cells:
                size = [int(re.sub(r"\D", "", cell[1].get(k) or "") or 1) for k in ("colspan", "rowspan")]
                if size != [1, 1]:
                    table.spans.append([len(table.rows), len(row), *size])
                row.append(self.inline([cell]))
            table.rows.append(row)
        if not table.spans:  # lines that only make a gap
            table.rows = [r for r in table.rows if any(r)]
        table.rows = [r or [[]] for r in table.rows]
        return table

    # ── blocks ──
    def blocks(self, nodes, bold: bool = False) -> list[tuple[int, Node, bool]]:
        """(indentation, node, centred)"""
        out, loose = [], []
        flags = frozenset({"b"} if bold else ())

        def paragraph(kids, indent=0, centred=False, heading=False):
            found = self.inline(kids, flags)
            if not found:
                return
            node = Node("paragraph", runs=found, anchor=self.waiting)
            self.waiting = None
            node.title = [Run("h")] if heading else []  # only a mark for structure()
            out.append((indent, node, centred))

        def close():
            if loose:
                paragraph(list(loose))
                loose.clear()

        for node in nodes:
            if not has_block(node):
                if not isinstance(node, str) and node[0] == "a" and node[1].get("name") and not node[2] and not loose:
                    if not node[1]["name"].startswith("fna"):
                        self.place(node[1]["name"])
                    continue
                if not isinstance(node, str) and node[0] == "br" and not loose:
                    continue
                loose.append(node)
                continue
            close()
            tag, attrs, children = node
            style = (attrs.get("style") or "").replace(" ", "")
            inner = bold or "font-weight:bold" in style
            if tag == "table":
                rows = list(self.rows(node))
                if len(rows) == 1 and len(rows[0]) == 1:  # a frame around text
                    out += self.blocks(rows[0][0][2], inner)
                    continue
                table = self.table(node)
                if any(any(r) for r in table.rows):
                    out.append((0, table, False))
            elif tag == "dl":
                base, item = indent_of(node), None
                for child in children:
                    if isinstance(child, str):
                        if child.strip():
                            paragraph([child], base)
                    elif child[0] == "dt":
                        item = child
                    elif child[0] == "dd":
                        out.append((base, self.item(item, child, inner), False))
                        item = None
                    else:
                        out += self.blocks([child], inner)
            elif tag in ("ul", "ol"):
                for i, child in enumerate((c for c in children if not isinstance(c, str)), 1):
                    out.append((indent_of(node), self.item(None, child, inner), False))
            elif tag == "hr":
                continue
            elif any(has_block(c) for c in children):
                more = self.blocks(children, inner)
                shift = indent_of(node)
                out += [(i + shift, n, c or "text-align:center" in style) for i, n, c in more]
            else:
                paragraph([[tag if tag in ("h3", "h4", "h5", "h6") else "span", attrs, children]], indent_of(node), "text-align:center" in style, tag in ("h3", "h4", "h5", "h6"))
        close()
        return out

    def item(self, dt, dd, bold: bool) -> Node:
        flags = frozenset({"b"} if bold else ())
        mark = self.inline([["span", dt[1], dt[2]]], flags) if dt else []
        anchor, self.waiting = self.waiting, None
        kids = nest(self.blocks(dd[2], bold or "font-weight:bold" in (dd[1].get("style") or "").replace(" ", "")))
        plain = flatten(mark).strip()
        node = Node("paragraph", anchor=anchor)
        first = kids.pop(0) if kids and kids[0].kind == "paragraph" and not kids[0].number and not (anchor and kids[0].anchor) else None
        if first:
            node.runs, node.anchor = first.runs, anchor or first.anchor
            kids = first.children + kids
        if mark and all(_simple(r) for r in mark) and "\n" not in plain:
            node.number = plain
        elif mark:
            node.runs = [*mark, Run(" "), *node.runs]
        node.children = kids
        return node


def _simple(run: Run) -> bool:
    return run.kind in ("text", "b") and all(_simple(r) for r in run.runs)


def nest(found: list[tuple[int, Node, bool]]) -> list[Node]:
    """What is indented as deep as the text of the item before it belongs to that item."""
    out: list[Node] = []
    last: tuple[int, Node] | None = None
    for indent, node, _ in found:
        if last and indent > last[0] and last[1].kind != "table":
            last[1].children.append(node)
        else:
            out.append(node)
            last = (indent, node) if node.number else None
    return out


def all_bold(runs: list[Run]) -> bool:
    def bold(r: Run) -> bool:
        return r.kind == "b" or r.kind in ("u", "i", "link", "struck") and bool(r.runs) and all(bold(c) for c in r.runs) or not (r.text + flatten(r.runs)).strip() and r.kind != "image"
    return bool(flatten(runs).strip()) and all(bold(r) for r in runs)


def unbold(runs: list[Run]) -> list[Run]:
    return [x for r in runs for x in (unbold(r.runs) if r.kind == "b" else [Run(**{**r.__dict__, "runs": unbold(r.runs)})])]


def structure(found: list[tuple[int, Node, bool]], title: str) -> list[Node]:
    """Headings, each with the paragraphs up to the next one."""
    def words(text: str) -> str:
        return " ".join(re.findall(r"\w+", text.lower()))

    out = [Node("heading")]
    rest: list[tuple[int, Node, bool]] = []

    def flush():
        out[-1].children += nest(rest)
        rest.clear()

    for indent, node, centred in found:
        text = flatten(node.runs).strip()
        full = f"{node.number or ''} {text}".strip()
        marked = bool(node.title)
        node.title = []
        numbered = NUMBERED.match(full + " ")
        if (node.kind == "paragraph" and text and len(full) <= 250 and (marked or all_bold(node.runs))
                and (marked or centred or numbered) and not re.match(r"[vV]om\b|[-–—(]", full) and not re.search(r"[,;]$", full)
                and not any(r.kind in ("table", "image") for r in node.runs) and words(full) != words(title)):
            flush()
            depth = len(m[0].strip(" .)").split(".")) if (m := re.match(r"\d+(?:\.\d+)*[.)]?\s", full + " ")) else 1
            plain = [Run(r.text.replace("\n", " "), r.kind, r.law, r.section, r.url, r.runs) for r in unbold(node.runs)]
            before = out[-1]
            if (centred and not node.number and not numbered and before.title and not before.children and not before.number and not node.children
                    and re.fullmatch(r"(?:[IVX]+|\d+|[A-Z]|(?:Teil|Abschnitt|Kapitel) (?:[IVX]+|\d+|[A-Z]))\.?", flatten(before.title).strip())):
                before.title += [Run(" "), *_oneline(plain)]  # a number on a line of its own, and its title
                before.anchor = before.anchor or node.anchor
                continue
            out.append(Node("heading", number=node.number, title=_oneline(plain), level=min(depth, 4), anchor=node.anchor))
            if node.children:
                out[-1].children += node.children
        else:
            rest.append((indent, node, centred))
    flush()
    for i, node in enumerate(n for n in out if n.title):
        node.anchor = node.anchor or f"abschnitt-{i + 1}"
    return [n for n in out if n.title or n.children]


def _oneline(runs: list[Run]) -> list[Run]:
    for r in runs:
        r.text = r.text.replace("\n", " ")
        _oneline(r.runs)
    return runs


def _heads(nodes: list[Node], prefix: str) -> None:
    for n in nodes:
        if n.kind == "heading" and n.anchor and n.anchor.startswith("abschnitt-"):
            n.anchor = prefix + n.anchor


def source_words(html: str) -> str:
    """The words of the page, read a second time without the parser above."""
    html = re.sub(r"<!--.*?-->", "", html, flags=re.S)
    html = re.sub(r"</?(?:a|b|strong|em|i|u|span|sup|sub|font|wbr|verweis[\w.]*|s|small|linkanzeigen)(?:\s[^>]*)?/?>", "", html)
    return unescape(re.sub(r"<[^>]+>", " ", html))


def read(ident: str) -> tuple[str, dict, str, list[str], list[str]]:
    """(markdown, facts, title, errors, pictures)"""
    raw = (RAW / f"{ident}.htm").read_bytes()
    title = " ".join(unescape(re.sub(r"<[^>]*>", " ", re.search(r'<h1 class="headline">(.*?)</h1>', raw.decode("cp1252", "replace"), re.S)[1])).split())
    main = content(raw)
    # Annexes that are pages of their own, in the order in which the text names them.
    places, queue, pages, lost = {}, [("", main)], [], 0
    names: dict[str, str] = {}
    errors: list[str] = []
    while queue:
        file, html = queue.pop(0)
        pages.append((file, html))
        for href, label in re.findall(r'<a [^>]*?href="([^"#:]+\.html?)(?:#[^"]*)?"[^>]*>(.*?)</a>', html, re.S):
            href, label = unescape(href).removeprefix("./"), " ".join(unescape(re.sub(r"<[^>]*>", " ", label)).split())
            if href.startswith("bsvwvbund") or ".." in href:
                continue
            if len(label) > len(names.get(href, "")):
                names[href] = label
            if href in places:
                continue
            path = RAW / "files" / href
            if not path.exists():
                errors.append(f"annex not downloaded: {href}")
                continue
            places[href] = f"anlage-{len(places) + 1}"
            queue.append((href, content(path.read_bytes())))
    body, words, pictures, files, same = [], [], set(), [], {}
    for file, html in pages:
        prefix = places[file] + "-" if file else ""
        page = Page(html, prefix, places)
        nodes = structure(page.blocks(page.tree[2]), title)
        _heads(nodes, prefix)
        if file:
            body.append(Node("heading", title=[Run(names[file])], level=1, anchor=places[file]))
            words.append(names[file])
        body += nodes
        words.append(source_words(html))
        same |= page.same
        lost += page.lost
        pictures |= page.pictures
        files += [f for f in page.files if f not in files]
    law = Law(ident, "germany", "de", title, "consolidated", Source(NAME, "", "", "", "", ""), body=body)
    if _shared.get("references"):
        for part in body:
            _shared["references"].apply(Law(**{**law.__dict__, "body": [Node("heading", children=[part])]}), None)
    text = render_body(law, {}, _link)
    standing = set(re.findall(r'<span id="([^"]+)"', text))
    for name in set(re.findall(r"\]\(#([^)]+)\)", text)) - standing:
        if same.get(name) in standing:
            text = text.replace(f"](#{name})", f"](#{same[name]})")
        else:  # a place that the page itself lacks: the words stay, without a link
            text = re.sub(rf"(?<!\\)\[((?:\\.|[^\[\]\\])*)\]\(#{re.escape(name)}\)", r"\1", text)
    first = text.split("\n", 1)
    a, b = " ".join(words).split(), check.page_words(re.sub(r"<small>.*?</small>", " ", first[1]))
    if a != b:
        i = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
        errors.append(f"{len(a)} words in the source, {len(b)} on the page; at {i}: source “{' '.join(a[max(0, i - 4):i + 6])}”, page “{' '.join(b[max(0, i - 4):i + 6])}”")
    errors += check.broken_links(text)
    errors += [f"picture not downloaded: {p}" for p in sorted(pictures) if not (RAW / "files" / p).exists()]
    day = re.match(r"bsvwvbund_(\d\d)(\d\d)(\d{4})_", ident)
    published = re.search(r"Fundstelle:?\s*([^\n]+)", re.sub(r"[ \xa0]+", " ", unescape(re.sub(r"<[^>]+>", "", re.sub(r"</p>|<br ?/>", "\n", main)))))
    facts = {"date": f"{day[3]}-{day[2]}-{day[1]}", "published_in": [published[1].strip()] if published and published[1].strip() else [],
             "annexes": len(files), "lost": lost}
    return text, facts, title, errors, sorted(pictures)


_shared: dict = {}


def _link(run: Run) -> str | None:
    if run.url:
        return run.url
    if run.law:
        return f"../../{_shared['targets'][run.law].collection}/germany/{run.law}.md#{run.section}"
    return f"#{run.section}"


def start(targets, names) -> None:
    from germany.references import References
    _shared.update(targets=targets, references=References(names, targets, {"laws", "regulations"}))


def name_of(ident: str) -> str:
    """The date first, so that the files stand in order."""
    day, rest = ident.removeprefix("bsvwvbund_").split("_", 1)
    return f"{day[4:]}-{day[2:4]}-{day[:2]}-{re.sub(r'[^a-z0-9-]', '', rest.lower())}"


def write(job: tuple[str, dict, bool]) -> tuple[str, list[str], dict]:
    ident, listed, dry_run = job
    try:
        text, facts, title, errors, pictures = read(ident)
    except Exception as error:  # noqa: BLE001 - every text that fails is reported
        return ident, [repr(error)], {}
    facts |= {"title": title, "headings": text.count("\n## ") + text.count("\n### "), "pictures": len(pictures), "links": text.count("](../../"), "size": len(text)}
    if not errors and not dry_run:
        fields = {
            "title": title, "kind": "Verwaltungsvorschrift", "issuer": listed["issuer"], "publication_date": facts["date"],
            "published_in": facts["published_in"], "annex_files": facts["annexes"] or None, "pictures_missing": facts["lost"] or None, "text_version": "consolidated",
            "source_name": NAME, "source_url": f"{BASE}{ident}.htm",
            "source_retrieved_at": datetime.date.fromtimestamp((RAW / f"{ident}.htm").stat().st_mtime).isoformat(),
            "generated_by": "pipeline/germany/guidelines.py",
        }
        OUT.mkdir(parents=True, exist_ok=True)
        head = render_frontmatter([f"{k}: {json.dumps(v, ensure_ascii=False)}" for k, v in fields.items() if v not in (None, [], "")])
        (OUT / f"{name_of(ident)}.md").write_text(head + text, encoding="utf-8", newline="\n")
        for p in pictures:
            to = ROOT / "site/static" / PICTURES.lstrip("/") / p
            to.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(RAW / "files" / p, to)
    return ident, errors, facts


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--id", action="append")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    listed = json.loads((RAW / "index.json").read_text(encoding="utf-8"))
    idents = [i for i in listed if not args.id or name_of(i) in args.id or i in args.id]
    from germany.convert import index, targets_of
    from germany.references import names_of
    with ProcessPoolExecutor(8, initializer=start, initargs=(targets_of(), names_of(index()))) as pool:
        results = list(pool.map(write, [(i, listed[i], args.dry_run) for i in idents], chunksize=4))
    failed = {i: e for i, e, _ in results if e}
    for ident, errors in failed.items():
        print(f"FAIL  {ident}", *errors[:3], sep="\n        ")
    facts = [f for _, e, f in results if not e]
    print(f"{len(facts)} of {len(results)} passed; {sum(f['links'] for f in facts)} links to laws, {sum(f['pictures'] for f in facts)} pictures, "
          f"{sum(f['annexes'] for f in facts)} annexes that are PDF files, {sum(not f['headings'] for f in facts)} without headings, {sum(f['size'] for f in facts) >> 20} MB")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
