#!/usr/bin/env python3
"""Law of Brandenburg: the pages of BRAVORS -> Markdown.

https://bravors.brandenburg.de shows one text in <div class="reiterbox_innen_text">, written by hand in an editor.
The rules are those of Saxony (saxony.py): an unknown tag is an error, and every word of the source must be on the page.
"""
from __future__ import annotations

import copy
import re
import sys
from pathlib import Path

from lxml import html as lxml_html

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "pipeline"))

from common.law_markdown import escape, render_body  # noqa: E402
from common.law_model import Law, Node, Source  # noqa: E402
from germany import check, saxony  # noqa: E402
from germany.orders import letters  # noqa: E402
from germany.saxony import day, squeeze  # noqa: E402

CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]|&#(?:0*(?:[0-8]|1[124-9]|2\d|3[01])|x0*(?:[0-8bcef]|1[0-9a-f]));", re.I)  # nothing is printed for them
SITE = "https://bravors.brandenburg.de"
ROMAN = [(1000, "m"), (900, "cm"), (500, "d"), (400, "cd"), (100, "c"), (90, "xc"), (50, "l"), (40, "xl"), (10, "x"), (9, "ix"), (5, "v"), (4, "iv"), (1, "i")]
STYLES = {"a": "lower-alpha", "A": "upper-alpha", "i": "lower-roman", "I": "upper-roman", "1": "decimal",
          "lower-latin": "lower-alpha", "upper-latin": "upper-alpha"}
BULLETS = {"disc", "circle", "square", "none"}


def letters_of(n: int) -> str:
    out = ""
    while n:
        n, k = divmod(n - 1, 26)
        out = chr(97 + k) + out
    return out


def roman(n: int) -> str:
    out = ""
    for value, sign in ROMAN:
        while n >= value:
            out, n = out + sign, n - value
    return out


def style_of(x) -> str:
    m = re.search(r"list-style(?:-type)?\s*:\s*([a-z-]+)", x.get("style") or "")
    if m:
        return STYLES.get(m[1], m[1])
    kind = x.get("type") or "decimal"
    return STYLES.get(kind, "decimal" if kind not in BULLETS else kind)  # type="aa" is no type: a browser counts 1, 2, 3


def numbered(x) -> dict:
    """What a browser prints before the entries of <ol>: entry -> sign."""
    out, n, kind = {}, int(x.get("start") or 1), style_of(x)
    for y in x:
        if y.tag != "li":
            continue
        if (y.get("value") or "").isdigit():
            n = int(y.get("value"))
        own = style_of(y) if y.get("style") and "list-style" in y.get("style") or y.get("type") else kind
        if own in BULLETS:
            out[y] = None
        elif own == "decimal":
            out[y] = f"{n}."
        elif own in ("lower-alpha", "upper-alpha", "lower-roman", "upper-roman"):
            sign = letters_of(n) if "alpha" in own else roman(n)
            out[y] = (sign.upper() if own.startswith("upper") else sign) + "."
        else:
            raise ValueError(f"list style {own}")
        n += 1
    return out


class Page(saxony.Page):
    folder = "/img/germany/brandenburg"

    @staticmethod
    def link(href: str) -> str | None:
        if href.startswith("/") and not href.startswith("//"):
            return SITE + saxony.plain(href)
        return saxony.plain(href) if re.match(r"https?://", href) else None

    @staticmethod
    def picture(address: str) -> str | None:
        address = address.removeprefix(SITE)
        return re.sub(r"[^\w.-]", "_", address.strip("/").removeprefix("sixcms/media.php/")) if address.startswith("/") else None

    def items(self, x) -> list[Node]:
        if x.tag == "dl":
            return super().items(x)
        signs, out = numbered(x) if x.tag == "ol" else {}, []
        for y in x:
            if y.tag == "li":
                if signs.get(y):
                    self.numbers.append(signs[y])
                out.append(self.entry(signs.get(y), self.blocks(y)))
            elif y.tag in ("ol", "ul"):  # a list right in a list belongs to the entry before it
                inner = self.items(y)
                if out:
                    out[-1].children += inner
                else:
                    out += inner
            elif isinstance(y.tag, str):
                line = lxml_html.Element("div")
                line.append(copy.deepcopy(y))
                out += self.blocks(line)
        return out


def printed(x) -> str:
    out = []

    def read(e, sign: str | None) -> None:
        apart = " " if e.tag in saxony.BLOCKS else ""
        out.append(apart + (f"{sign} " if sign else "") + (e.text or "" if isinstance(e.tag, str) else ""))
        signs = numbered(e) if e.tag == "ol" else {}
        for y in e:
            read(y, signs.get(y))
            out.append(y.tail or "")
        out.append(apart)

    read(x, None)
    return "".join(out)


def convert(path: Path) -> tuple[str, dict, str, list[str], dict]:
    root = lxml_html.fromstring(CONTROL.sub("", saxony.WORDS.sub("&lt;", path.read_text(encoding="utf-8"))))
    found = root.xpath('//div[@class="reiterbox_innen_text"]')
    title = squeeze(root.xpath('string(//h2[@id="norm_title"])'))
    head = root.xpath('//div[@class="reiterbox_innen_kopf"]')
    if not found and (found := root.xpath('//div[@class="beitrag"]')):  # the other layout, of many guidelines: all in one box
        first = found[0].find(".//h1")
        title = squeeze(first.text_content()) if first is not None else ""
        head = [y for y in found[0].iter("div") if y.get("class") == "center" and first is not None and y.getprevious() is first]
        for y in ([first] if first is not None else []) + head:
            y.drop_tree()  # its tail stays
    for x in found[0].iter("h1") if found else ():  # the title once more, in the text itself
        x.tag = "h2"
    if not found or not title:
        return path.stem, {}, "", ["no text on the page"], {}
    article = found[0]
    for x in article.xpath(".//input"):  # a form: what a browser shows for it
        x.tail = {"checkbox": "☐", "radio": "○"}.get(x.get("type"), "____") + (x.tail or "")
        x.drop_tree()
    for x in article.xpath('.//img[@src=""]'):  # the template's own place for a picture, unused
        x.drop_tree()
    annexes = []
    for x in article.xpath('.//*[@id="att_headline"]'):  # the list of the site itself, with the size of each file
        files = x.getnext()
        annexes = [(squeeze(a.text_content()), SITE + saxony.plain(a.get("href"))) for a in files.iter("a")]
        files.drop_tree()
        x.drop_tree()
    source, words = letters(article.text_content()), printed(article)
    state = squeeze(" ".join(t for t in head[0].itertext())) if head else ""
    page = Page(article)
    law = Law(path.stem, "germany", "de", title, "consolidated", Source("", "", "", "", "", ""), body=page.nodes)
    body = render_body(law, {}, lambda run: run.url)
    source += letters("".join(page.numbers))
    text = body.split("\n", 1)[1]
    ours = letters("".join(check.page_words(text)))
    errors = [f"unknown tags {dict(page.unknown)}"] if page.unknown else []
    if source != ours:
        errors.append(f"letters lost {dict((source - ours).most_common(9))}, added {dict((ours - source).most_common(9))}")
    else:
        errors += check.joined(words, text)
    if annexes:
        body = body.rstrip("\n") + "\n\n## Anlagen\n\n" + "".join(f"- [{escape(name)}]({url})\n" for name, url in annexes)
    state = state.removeprefix(title).strip()
    return path.stem, {"title": title, "publication_date": day(state), "status": state}, body, errors, {"files": page.pictures}
