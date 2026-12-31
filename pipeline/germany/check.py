"""Compares a finished page with the XML it was made from, word for word and in order.

The words of the source are read here a second time, by code that shares nothing with the parser, and the words of
the page are read back from its Markdown.
"""
from __future__ import annotations

import html
import re
import xml.etree.ElementTree as ET

APART = {"BR", "P", "DT", "DD", "LA", "entry", "Title", "Subtitle", "Ident", "Content", "TOC", "Footnote", "titel", "enbez",
         "gliederungsbez", "gliederungstitel", "pre", "langue", "IMG", "table", "row", "DL", "text", "fussnoten", "Split", "FnArea"}
EXTRA = "Hinweise der Quelle"  # our heading over the notes on the whole text


def source_words(xml: bytes) -> list[str]:
    root = ET.fromstring(xml)
    label = {f.get("ID"): "".join(f.get(k) or "" for k in ("Prefix", "FnZ", "Postfix")) or "*" for f in root.iter("Footnote")}
    out: list[str] = []

    def read(e: ET.Element) -> None:
        gap = " " if e.tag in APART else ""
        out.append(gap)
        if e.tag == "FnR":
            out.append(label[e.get("ID")])
        elif e.tag == "FILE":
            out.append("PDF-Datei")
        elif e.tag == "Accolade":
            out.append("{" if e.get("Align") == "left" else "}")
        elif e.tag == "QuoteL":
            out.append("„")
        elif e.tag == "QuoteR":
            out.append("“")
        elif e.tag == "Footnote":
            out.append(label[e.get("ID")] + " ")
        out.append(e.text or "")
        for child in e:
            read(child)
            out.append(child.tail or "")
            if e.tag == "FnArea":
                out.append(" ")
        out.append(gap)

    norms = root.findall("norm")
    last: list[ET.Element] = []
    for i, norm in enumerate(norms):
        data, text, notes = norm.find("metadaten"), norm.find("textdaten/text"), norm.find("textdaten/fussnoten")
        if i == 0:
            names = [" ".join("".join(data.find(t).itertext()).split()) for t in ("kurzue", "amtabk") if data.find(t) is not None]
            spaced = data.find("langue")
            out.append(" ".join(" ".join(x.replace("\n", " ") for x in _texts(spaced)).split()) if spaced.find("BR") is not None else "".join(spaced.itertext()))
            out.append(f" ({' - '.join(names)}) " if names else " ")
        else:
            for tag in ("gliederungseinheit/gliederungsbez", "gliederungseinheit/gliederungstitel", "enbez", "titel"):
                part = data.find(tag)
                if tag.endswith("gliederungsbez") and data.findtext("enbez") \
                        and not "".join("".join(t.itertext()) for t in data.findall("gliederungseinheit/gliederungstitel")).strip():
                    continue  # which part a provision belongs to: not shown on the official site
                if part is not None:
                    if tag == "enbez":
                        out.append(f" {(part.text or '').replace('(XXXX)', '')} ")
                    else:
                        read(part)
        if text is not None:
            read(text)
        if notes is not None:
            if i == 0:
                last.append(notes)
            else:
                read(notes)
    for notes in last:
        read(notes)
    return "".join(out).split()


def _texts(e: ET.Element):
    yield e.text or ""
    for child in e:
        yield from _texts(child)
        yield child.tail or ""


def page_words(markdown: str) -> list[str]:
    lines = []
    for line in markdown.split("\n"):
        if re.fullmatch(r"\s*\|(?: --- \|)+", line):
            continue
        line = re.sub(r"^\s*(?:- |#+ )", " ", line)
        line = re.sub(r"(?<!\\)\|", " ", line)
        lines.append(line)
    text = "\n".join(lines).replace(f" {EXTRA} ", " ", 1) if f" {EXTRA} " in "\n".join(lines) else "\n".join(lines)
    text = re.sub(r"<br/>|</?(?:table|thead|tbody|tr|t[dh])(?: [^>]*)?>|<img [^>]*>|<span [^>]*/>", " ", text)
    text = re.sub(r"</?(?:sub|sup|b|i|u|small|del)>|(?<!\\)\*\*", "", text)
    text = re.sub(r"(?<!\\)\[((?:\\.|[^\]\\])*)\]\([^)]*\)", r"\1", text)
    return html.unescape(re.sub(r"\\(.)", r"\1", text)).split()


def joined(source: str, markdown: str) -> list[str]:
    """Words that stand apart in the source and run together on the page. The page must have the same signs in the same order."""
    def signs(words: list[str]) -> tuple[str, set[int]]:
        ends, n = set(), 0
        for w in words:
            n += len(w)
            ends.add(n)
        return "".join(words), ends
    (a, apart), (b, ours) = signs(source.split()), signs(page_words(markdown))
    if a != b:
        i = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
        return [f"order: source “{a[max(0, i - 25):i + 25]}”, page “{b[max(0, i - 25):i + 25]}”"]
    lost = sorted(apart - ours)
    return [f"{len(lost)} lost spaces: " + ", ".join(a[max(0, i - 12):i] + "|" + a[i:i + 12] for i in lost[:4])] if lost else []


def compare(xml: bytes, markdown: str) -> list[str]:
    """Empty if every word of the source is on the page, in its order, and no other."""
    # "(7)¹Die": the page sets the number of a paragraph apart from what follows.
    a, b = (re.sub(r"(?<!\S)(\(\d+[a-z]*\))(?=\S)", r"\1 ", " ".join(w)).split() for w in (source_words(xml), page_words(markdown)))
    if a == b:
        return []
    i = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
    return [f"{len(a)} words in the source, {len(b)} on the page; first difference at word {i}: "
            f"source “{' '.join(a[max(0, i - 4):i + 6])}”, page “{' '.join(b[max(0, i - 4):i + 6])}”"]


def broken_links(markdown: str) -> list[str]:
    """Links to a place on the same page that does not exist."""
    places = set(re.findall(r'<span id="([^"]+)"', markdown))
    lost = sorted({a for a in re.findall(r"\]\(#([^)]+)\)", markdown) if a not in places})
    return [f"links without a target: {lost[:5]}"] if lost else []


def gaps(markdown: str) -> list[str]:
    """Paragraphs (1), (2), (4) of one provision: the source or the parser left one out. Reported, not repaired."""
    out, section, last = [], "", 0
    for line in markdown.split("\n"):
        if line.startswith("#"):
            section, last = re.sub(r"<[^>]*>|\\", "", line).strip("# "), 0
        m = re.match(r"- \*\*\((\d+)([a-z]*)\)\*\*", line)
        if m:
            n = int(m[1])
            if n not in (last, last + 1) and not (last == 0 and n == 1):
                out.append(f"{section[:60]}: ({last}) → ({m[1]}{m[2]})")
            more = re.match(r"- \*\*\(\d+[a-z]*\)\*\* (?:bis|und) \((\d+)[a-z]*\)", line)  # "(2) bis (4) (weggefallen)"
            last = int(more[1]) if more else n
    return out
