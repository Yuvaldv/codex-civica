"""Links from one provision to another, made only when the target is certain. Otherwise the text stays plain.

A reference to another text needs the name of the text in full ("§ 433 des Bürgerlichen Gesetzbuchs"), and the name must
belong to one text only. A reference without a name leads to the same text, but only if its sentence names no other.
"""
from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass

from common.law_model import Law, Node, Run
from germany.gii_parser import words

MONTHS = "Januar Februar März April Mai Juni Juli August September Oktober November Dezember".split()
# Names of more than one word, as they stand after "des" or "der". SGB: the book is part of the name.
BOOKS = "Ersten Zweiten Dritten Vierten Fünften Sechsten Siebten Achten Neunten Zehnten Elften Zwölften Dreizehnten Vierzehnten".split()
NAMED = {
    "Bürgerlichen Gesetzbuchs": "bgb", "Bürgerlichen Gesetzbuches": "bgb", "Grundgesetzes": "gg",
    **{f"{book} Buches Sozialgesetzbuch": f"sgb_{i}" for i, book in enumerate(BOOKS, 1)},
}
UNIT = r"(?:Absatz|Abs\.|Satz|Nummer|Nr\.|Buchstabe|Doppelbuchstabe|Halbsatz|Alternative)"
ONE = re.compile(rf"(?P<mark>§|Artikel|Art\.)\s(?P<number>\d+[a-z]?)(?![\w])(?P<rest>(?:\s{UNIT}\s(?:\d+[a-z]?|[a-z]{{1,2}})(?!\w))*)")
# "§ 266 Absatz 1 Satz 3 oder Satz 4", "§ 308 Absatz 1 bis 5": more of the same provision, if the kind of unit is one that
# the reference already names. "§ 268 Absatz 7 oder Nummer 3" may mean a number 3 elsewhere, so it ends before "oder".
MORE = re.compile(rf"(?:,|\s(?:und|oder|bis|sowie))\s(?:(?P<unit>{UNIT})\s(?P<value>\d+[a-z]?|[a-z]{{1,2}})(?!\w)|(?P<bare>\d+[a-z]?|[a-z])(?!\w))"
                  rf"(?P<rest>(?:\s{UNIT}\s(?:\d+[a-z]?|[a-z]{{1,2}})(?!\w))*)")
SAME = {"Abs.": "Absatz", "Nr.": "Nummer"}
AFTER_OTHER = re.compile(r"\s(?:in der|in seiner|in ihrer|idF|a\. ?F)|\s\(")
# A word that may name another text anywhere in the sentence.
OTHER = re.compile(r"(?i:gesetz|gesetzbuch|ordnung|staatsvertrag|einigungsvertrag|abkommen|richtlinie|übereinkommen|satzung|statut|buch|kodex|konvention|charta|protokoll|übereinkunft|erla(?:ss|ß)|tarifvertrag|teil i+)(?:e?s|en|e)?(?!\w)"
                   r"|\bVertrag(?:e?s)?\s(?:über|vom)|\b[A-ZÄÖÜ][A-Za-zäöüß]*[A-ZÄÖÜ]\b")
OWN = re.compile(r"\b(?:dieses Gesetzes|dieser Verordnung|dieses Gesetzbuchs|dieses Buches)\b")
# "§ 66 in der am 1. Januar 2016 geltenden Fassung" is not the provision as it reads today.
OLDER = re.compile(r"(?:[^.;]|(?<=\d)\.)*\b(?:Fassung|idF|a\. ?F\.)")


@dataclass
class Target:
    collection: str
    date: str | None
    anchors: set[str]


def names_of(index: dict[str, dict]) -> dict[str, str]:
    """Name as it stands after "des"/"der" -> id, for names that one text only has."""
    owners: dict[str, set[str]] = {}
    for ident, meta in index.items():
        for name in {meta.get("short_title"), meta.get("long_title")} - {None}:
            if re.fullmatch(r"[A-ZÄÖÜ][\w-]+", name):
                forms = ([name + "es"] if name.endswith("gesetz") else [name + "s", name + "es"] if name.endswith("buch")
                         else [name] if name.endswith("ordnung") else [])
                for form in forms:
                    owners.setdefault(form, set()).add(ident)
    return {**{form: next(iter(ids)) for form, ids in owners.items() if len(ids) == 1}, **NAMED}


def end_of(text: str, m: re.Match) -> int:
    """Where the reference ends, with the units that go on from it."""
    end, named = m.end(), [SAME.get(u, u) for u in re.findall(UNIT, m["rest"])]
    while named and (more := MORE.match(text, end)):
        if more["unit"]:
            if SAME.get(more["unit"], more["unit"]) not in named:
                break
        else:
            after = text[more.end("bare"):]
            if more["bare"].isalpha() != (named[-1] == "Buchstabe") or re.match(rf"\. (?:{'|'.join(MONTHS)})", after) \
                    or re.match(rf"\s(?!{UNIT})[A-ZÄÖÜ]", after):  # "bis 31. Dezember", "und 3 Prozent"
                break
        end = more.end()
        first = SAME.get(more["unit"], more["unit"]) if more["unit"] else named[-1]
        named = [*named[:named.index(first) + 1], *(SAME.get(u, u) for u in re.findall(UNIT, more["rest"]))]
    return end


class References:
    def __init__(self, names: dict[str, str], targets: dict[str, Target], collections: set[str]):
        self.names, self.targets, self.collections = names, targets, collections
        longest = sorted(names, key=len, reverse=True)
        self.name = re.compile(r"\s(?:des|der)\s(" + "|".join(map(re.escape, longest)) + r")(?![\w-])")
        self.made = 0

    def _elsewhere(self, text: str, end: int) -> tuple[str, int] | None:
        m = self.name.match(text, end)
        if not m or m[1] not in self.names:
            return None
        ident = self.names[m[1]]
        target = self.targets.get(ident)
        if not target or target.collection not in self.collections:
            return None
        following = text[m.end():]
        dated = re.match(r"\svom\s(\d{1,2})\. (\w+) (\d{4})", following)
        if dated:
            if dated[2] not in MONTHS or target.date != f"{dated[3]}-{MONTHS.index(dated[2]) + 1:02}-{int(dated[1]):02}":
                return None
            following = following[dated.end():]
        return None if re.match(AFTER_OTHER, following) and not following.startswith(" (BGBl.") else (ident, m.end())

    def split(self, text: str, own: Target | None) -> list[Run]:
        out, at = [], 0
        for m in ONE.finditer(text):
            if m.start() < at or text[:m.start()].endswith("§"):  # "§§ 119, 120" stays plain
                continue
            stop = end_of(text, m)
            anchor = f"{'paragraf' if m['mark'] == '§' else 'art'}-{m['number']}"
            other = self._elsewhere(text, stop)
            if other:
                ident, end = other
                known = anchor in self.targets[ident].anchors
                if not known:
                    continue
                run = Run(text[m.start():stop], kind="link", law=ident, section=anchor)
                out += [Run(text[at:m.start()]), run, Run(text[stop:end])]
                at = end
                self.made += 1
            elif own and anchor in own.anchors and self._alone(text, m.start(), stop):
                out += [Run(text[at:m.start()]), Run(text[m.start():stop], kind="link", section=anchor)]
                at = stop
                self.made += 1
        return [r for r in [*out, Run(text[at:])] if r.text] if out else [Run(text)]

    @staticmethod
    def _alone(text: str, begin: int, end: int) -> bool:
        """The sentence around the reference names no other text, and nothing after it says whose provision it is."""
        start = max(text.rfind(". ", 0, begin), text.rfind("\n", 0, begin)) + 1
        stop = re.compile(r"\.(?:\s+[A-ZÄÖÜ]|$)|\n").search(text, end)
        sentence = OWN.sub("", text[start:stop.start() if stop else len(text)])
        return not OTHER.search(sentence) and not re.match(r"\s+(?:des|der|jenes|jener|a\.)\s", OWN.sub("", text[end:])) \
            and "„" not in sentence and not OLDER.match(text[end:])

    def apply(self, law: Law, own: Target) -> None:
        def runs(rs: list[Run], use: Target | None) -> list[Run]:
            out = []
            for r in rs:
                if r.kind == "text":
                    out += self.split(r.text, use)
                else:
                    if r.kind in ("b", "i", "u"):
                        r.runs = runs(r.runs, None)
                    out.append(r)
            return out

        def visit(node: Node, use: Target | None) -> None:
            if node.kind == "table":
                node.rows = [[runs(cell, None) for cell in row] for row in node.rows]
                return
            if node.number and node.anchor:  # a footnote
                use = None
            # A sentence that goes on in a list, or after it, may name the other text there.
            around = "".join(words(r) for r in node.runs) + " ".join(everything(c) for c in node.children if not c.number)
            inside = around + " ".join(everything(c) for c in node.children)
            whole = all(r.kind in ("text", "sup") for r in node.runs)
            node.runs = runs(node.runs, use if whole and not (node.children and OTHER.search(OWN.sub("", inside))) else None)
            for child in node.children:
                visit(child, None if OTHER.search(OWN.sub("", around)) else use)

        for node in law.body:
            # In annexes, notes and tables of contents a bare number may belong to anything.
            provision = node.kind == "section" and re.match(r"(?:§|Art)", node.number or "")
            for child in node.children:
                visit(child, own if provision else None)


def everything(node: Node) -> str:
    cells = [r for row in node.rows for cell in row for r in cell]
    return " ".join(["".join(words(r) for r in [*node.runs, *cells]), *(everything(c) for c in node.children)])


def linker(targets: dict[str, Target], collection: str) -> Callable[[Run], str | None]:
    def link(run: Run) -> str | None:
        if run.url:
            return run.url
        if run.law is None:
            return f"#{run.section}"
        folder = targets[run.law].collection
        return (f"./{run.law}.md" if folder == collection else f"../../{folder}/germany/{run.law}.md") + f"#{run.section}"
    return link
