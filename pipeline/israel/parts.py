"""References to the parts of a law: "סימן ב' בפרק ג'", "התוספת הראשונה", "טופס 5 שבתוספת".

A reference leads to a heading only if exactly one heading fits it. "פרק זה" is no reference: the reader is there.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

_RANK = {"תוספת": 0, "שער": 1, "חלק": 2, "פרק": 3, "סימן": 4, "טופס": 5}
_ORDINALS = ("ראשונ", "שני", "שלישי", "רביעי", "חמישי", "שישי", "שביעי", "שמיני", "תשיעי", "עשירי")
_WORDS = {w + end: str(n) for n, w in enumerate(_ORDINALS, 1) for end in ("ה", "ת", "")} | {
    "ראשון": "1", "שנייה": "2", "שניה": "2", "ששי": "6", "ששית": "6", "שישית": "6"}
_LETTERS = {c: str(n) for n, c in enumerate("אבגדהוזחטי", 1)}
_KIND = r"(תוספת|שער|חלק|פרק|סימן|טופס)"
_NUMBER = r"[א-ת]{1,3}\d*|\d+[א-ת]{0,2}\d*"
_QUOTES = re.compile("[\"'׳״`’”]")
_PIECE = re.compile(rf"(?:[ושבלמכה]*){_KIND}(?=[\s:.(]|$)(?:\s+(?:מס\s+)?(ה?[א-ת]{{3,7}}|{_NUMBER})(?=[\s:.(–-]|$))?")


def _number(text: str | None) -> str | None:
    if text is None:
        return None
    word = text if text in _WORDS else text.removeprefix("ה") if len(text) > 3 else text
    return _WORDS.get(word) or _LETTERS.get(text, text)


def reference(text: str) -> list[tuple[str, str | None]] | None:
    """[(kind, number)] from the inside out. None if the text says anything else as well."""
    text = _QUOTES.sub("", re.sub(r"[־–]", "-", text)).strip()
    text = re.sub(r"^(?:או\s+|ו-)", "", text)
    out, at = [], 0
    for m in _PIECE.finditer(text):
        if text[at:m.start()].strip():
            return None
        number = _number(m[2])
        if number is None and m[1] != "תוספת" or number and len(number) > 3:
            return None
        out.append((m[1], number))
        at = m.end()
    if not out or text[at:].strip() or len({k for k, _ in out}) < len(out):
        return None
    return sorted(out, key=lambda p: -_RANK[p[0]])


@dataclass
class Heading:
    anchor: str
    path: tuple[tuple[str, str | None], ...]  # itself, then the headings around it


def headings(items: list[tuple[int, str, str]]) -> list[Heading]:
    """items: (level, title, anchor) in the order of the text."""
    out, open_ = [], []
    for level, title, anchor in items:
        title = _QUOTES.sub("", title).strip()
        m = _PIECE.match(title)
        me = (m[1], None if m[1] == "תוספת" and _number(m[2]) not in {*_WORDS.values(), *_LETTERS.values()}
              else _number(m[2])) if m and re.match(_KIND, title.removeprefix("ה")) else None
        open_ = [(at, p) for at, p in open_ if at < level] + [(level, me)]
        if me:
            out.append(Heading(anchor, tuple(p for _, p in reversed(open_) if p)))
    return out


def find(ref: list[tuple[str, str | None]], among: list[Heading], here: tuple = ()) -> str | None:
    """here: the path of the headings around the reference, if it is in the same text."""
    def fits(h: Heading) -> bool:
        return h.path[0] == ref[0] and all(p in h.path for p in ref[1:])

    if ref == [("תוספת", None)]:  # "the schedule": there is only one
        found = [h for h in among if h.path[0][0] == "תוספת"]
        return found[0].anchor if len(found) == 1 else None
    if ref[-1] == ("תוספת", None) and len(ref) > 1:
        if len({h.path[-1] for h in among if h.path[-1][0] == "תוספת"}) != 1:
            return None
        return find(ref[:-1], [h for h in among if h.path[-1][0] == "תוספת"])
    found = [h for h in among if fits(h)]
    for depth in range(len(here)):  # a sign of this chapter, a chapter of this part or schedule
        near = [h for h in found if h.path[1:] == here[depth + 1:]] if here[depth][0] == ref[0][0] else \
               [h for h in found if h.path[1:] == here[depth:]]
        if len(near) == 1:
            return near[0].anchor
    if len(ref) == 1 and ref[0][0] != "תוספת":
        found = [h for h in found if h.path[-1][0] != "תוספת"]  # not named, so not meant
        if ref[0][0] == "סימן" and any(p[0] == "פרק" for h in found for p in h.path[1:]):
            return None  # a sign of an unnamed chapter
    return found[0].anchor if len(found) == 1 else None
