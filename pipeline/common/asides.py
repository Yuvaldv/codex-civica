"""Takes the editor's remarks on the wording out of a law's text and lists them, for the end of the page.

Which notes are such remarks is for the country to say. The JSON of the law keeps them in their place.
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, replace

from common.law_model import Law, Node, Run

WORDS = 5  # of the text around a remark, to find its place


@dataclass
class Aside:
    title: str           # of the section or heading it stands in
    anchor: str | None
    context: str         # the words before it, or after it when it comes first
    note: Run


def plain(runs: list[Run]) -> str:
    return "".join(r.text + plain(r.runs) for r in runs)


def _leaves(runs: list[Run]):
    """Every stretch of text in order, with the notes marked "aside" as one."""
    for r in runs:
        if r.text or r.kind == "aside":
            yield r
        if r.kind != "aside":
            yield from _leaves(r.runs)


def set_aside(law: Law, is_aside: Callable[[str], bool]) -> tuple[Law, list[Aside]]:
    """A copy of the law without the remarks, and the remarks."""
    found: list[Aside] = []

    def mark(runs: list[Run], place: tuple[str, str | None]) -> list[Run]:
        out = []
        for r in runs:
            if r.kind == "note" and is_aside(plain([r])):
                out.append(replace(r, kind="aside"))
            else:
                out.append(replace(r, runs=mark(r.runs, place), table=r.table and copy(r.table, place)))
        return out

    def sweep(runs: list[Run]) -> list[Run]:
        out = [replace(r, runs=sweep(r.runs)) if r.kind != "aside" else r for r in runs if r.kind != "aside"]
        return [r for r in out if r.text or r.runs or r.table]

    def clean(runs: list[Run], place: tuple[str, str | None], number: str = "") -> list[Run]:
        runs = mark(runs, place)
        leaves = list(_leaves(runs))
        if not any(r.kind == "aside" for r in leaves):
            return runs
        for i, r in enumerate(leaves):
            if r.kind != "aside":
                continue
            before = next((x for x in reversed(leaves[:i]) if x.kind != "aside" and x.text), None)
            after = next((x for x in leaves[i + 1:] if x.kind != "aside" and x.text), None)
            if before is None:  # nothing but remarks before it
                if after:
                    after.text = after.text.lstrip(" ")
            elif after is None or after.text[0] in " \n.,;:)":
                before.text = before.text.rstrip(" ")
        for i, r in enumerate(leaves):
            if r.kind != "aside":
                continue
            words = "".join(x.text for x in leaves[:i] if x.kind != "aside").split()
            rest = "".join(x.text for x in leaves[i + 1:] if x.kind != "aside").split()
            if words:
                context = ("…" if len(words) > WORDS else "") + " ".join(words[-WORDS:])
            else:
                context = " ".join([*number.split(), *rest[:WORDS]]) + ("…" if len(rest) > WORDS else "")
            found.append(Aside(*place, context, replace(r, kind="text")))
        return sweep(runs)

    def copy(node: Node, place: tuple[str, str | None]) -> Node:
        if node.kind in ("heading", "section"):
            own = [r for r in node.title if not (r.kind == "note" and is_aside(plain([r])))]
            place = (" ".join(f"{node.number or ''} {plain(own)}".split()), node.anchor)
        title = clean(node.title, place)
        runs = clean(node.runs, place, node.number or "")
        rows = [[clean(cell, place) for cell in row] for row in node.rows]
        children = [new for child in node.children if (new := copy(child, place)) is not None]
        new = replace(node, title=title, runs=runs, rows=rows, children=children)
        emptied = node.runs and not runs and not (node.number or children or rows or title or node.anchor)
        return None if emptied else new

    start = ("", None)
    body = {part: [new for node in getattr(law, part) if (new := copy(node, start)) is not None] for part in ("preamble", "body")}
    return replace(law, **body), found
