"""Checks on a parsed law. An error blocks publication; it is never ignored."""
from __future__ import annotations

import re
from collections import Counter

from common.law_model import Law, flatten, walk
from israel.openlaw_parser import IMAGE_LABEL, split_page

_WORD = re.compile(r"\w+")
_FIX_LABEL = re.compile(r"\((?:תיקון|תקון|תיקונים):")  # stored as a field, not as text


def _source_words(content: str) -> Counter:
    """Words of the source with markup removed by plain regexes, on purpose sharing no
    code with the parser's inline reader, so that a parser bug cannot hide itself."""
    s = split_page(content)
    t = s.preamble + "\n" + s.body
    t = re.sub(r"\[\[(?:קובץ|תמונה|File|Image):[^\[\]]*\]\]", IMAGE_LABEL, t, flags=re.I)
    t = _FIX_LABEL.sub(" ", t)
    t = re.sub(r"&[lg]t;", " ", t)
    # In a formula "((" is not a note.
    t = re.sub("\u2066[^\u2069\n]*\u2069", lambda m: re.sub(r"[()]", " ", m[0]), t)
    # Nor in the name of a chemical in a table, where the two sides do not match: 2-((אתוקסי((1-מתיל)-אמינו)
    t = re.sub(r"(?m)^\|.*", lambda line: re.sub(r"[^|{}]+", lambda m: re.sub(r"[()]", " ", m[0])
               if m[0].count("((") != m[0].count("))") else m[0], line[0]), t)
    t = re.sub(r"</?(?:s|sub|sup)>|<עוגן[^<>]*>|\(\(|\)\)|'{2,3}", "", t)
    t = re.sub(r"</?(?:עוגן|[a-zA-Z]+)(?:[\s:][^<>]*|/)?>", " ", t)  # not "10<t≤25"
    t = re.sub(r"\{\|.*", " ", t)  # table attributes
    t = re.sub(r"[\w-]+=\"[^\"]*\"", " ", t)
    t = re.sub(r"\b(?:width|colspan|rowspan)=[\w%]+(?=[ \t]*\|)", " ", t)
    t = re.sub(r"\{\{\s*עמודות\s*\|\s*\d+\s*\|", "", t)
    t = t.replace("לוח_השוואה", " ")
    t = t.replace("{{ש}}", " ").replace("{{ריק}}", "")
    t = re.sub(r"\{\{מוקטן\|([^|{}]*)\}\}(?=\w)", r"\1", t)
    t = re.sub(r"\{\{[^|{}]*\|", "", t)
    t = re.sub(r"(?<!\[)\[https?://[^\s\]]+ ", "", t)
    t = re.sub(r"\[\[[^\[\]|]*(?:\[[^\[\]|]*\][^\[\]|]*)*\|", "", t).replace("[[", "").replace("]]", "")
    return Counter(_WORD.findall(t))


def _law_words(law: Law) -> Counter:
    words: Counter = Counter()
    for n in walk(law.preamble + law.body):
        parts = [n.number or "", n.amended_by or "", flatten(n.title), flatten(n.runs)]
        parts += [flatten(c) for row in n.rows for c in row]
        words.update(_WORD.findall(_FIX_LABEL.sub(" ", " \n ".join(parts))))
    return words


def _markdown_words(md: str) -> Counter:
    t = re.sub(r"\]\([^()\s]*\)", "]", md)
    t = re.sub(r"(?<!\\)[\[\]]", "", t)
    t = re.sub(r"</?(?:small|del|sub|sup)>", "", t)
    t = re.sub(r"(?<!\\)</?[a-z][^>]*>", " ", t).replace("&amp;", "&")
    return Counter(_WORD.findall(re.sub(r"\\(.)", r"\1", t)))


def validate(law: Law, content: str, markdown: str, expected_id: str, *,
             needs_sections: bool = True) -> list[str]:
    errors = []
    if law.id != expected_id:
        errors.append(f"law id {law.id}, expected {expected_id}")
    src, got = _source_words(content), _law_words(law)
    if src != got:
        errors.append(f"round trip: missing {dict((src - got).most_common(8))}, "
                      f"added {dict((got - src).most_common(8))}")
    if lost := got - _markdown_words(markdown):
        errors.append(f"markdown lost {dict(lost.most_common(8))}")
    anchors = Counter(n.anchor for n in walk(law.body) if n.anchor)
    if dup := [a for a, n in anchors.items() if n > 1]:
        errors.append(f"duplicate anchors {dup}")
    if needs_sections and not any(n.kind == "section" for n in law.body):
        errors.append("no sections")
    if not got:
        errors.append("no text")
    if not law.history:
        errors.append("no publication history")
    return errors
