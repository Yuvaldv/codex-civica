"""Law -> Markdown body. Deterministic, country-blind; callers supply labels.

Provisions below section level are nested lists, so the hierarchy is visible both
on the site and in the raw file on GitHub.
"""
from __future__ import annotations

import re
from collections.abc import Callable

from common.asides import set_aside
from common.law_model import Law, Node, Run

_SPECIAL = re.compile(r"([\\`*_{}\[\]<>|~])")
_LINE_START = re.compile(r"^(\s*)(\d+(?=[.)])|[-+#=](?=\s|$|[-+#=]))")


def escape(text: str) -> str:
    text = _SPECIAL.sub(r"\\\1", text)
    return text.replace("&", "&amp;")


def _guard(line: str) -> str:
    """Stop source text such as '1. ' or '- ' from starting a Markdown block."""
    m = _LINE_START.match(line)
    if not m:
        return line
    if m.group(2).isdigit():
        return line[:m.end()] + "\\" + line[m.end():]
    return line[:m.start(2)] + "\\" + line[m.start(2):]


def _emphasis(mark: str, inner: str) -> str:
    core = inner.strip()
    if not core:
        return inner
    lead = inner[:len(inner) - len(inner.lstrip())]
    trail = inner[len(inner.rstrip()):]
    return f"{lead}<{mark}>{core}</{mark}>{trail}"


def render_runs(runs: list[Run], link: Callable[[Run], str | None]) -> str:
    out = []
    for r in runs:
        inner = escape(r.text) + render_runs(r.runs, link)
        if r.kind == "link":
            href = link(r)
            out.append(f"[{inner}]({href})" if href else inner)
        elif r.kind == "note":
            out.append(_emphasis("small", inner))
        elif r.kind == "struck":
            out.append(_emphasis("del", inner))
        elif r.kind in ("sub", "sup", "b", "i", "u"):
            out.append(f"<{r.kind}>{inner}</{r.kind}>")
        elif r.kind == "image":
            out.append(f'<img src="{r.url}" alt="{inner}" />')
        elif r.kind == "table":
            out.append(_html_table(r.table, link))
        else:
            out.append(inner)
    return "".join(out).replace("\n", "<br/>")


def _html_table(node: Node, link: Callable[[Run], str | None]) -> str:
    """Markdown has no merged cells and no table in a cell: one line of HTML, in which MDX still reads links."""
    spans = {(r, c): (cols, rows) for r, c, cols, rows in node.spans}
    html = []
    for r, row in enumerate(node.rows):
        tag = "th" if r < node.header_rows else "td"
        cells = []
        for c, cell in enumerate(row):
            cols, rows = spans.get((r, c), (1, 1))
            attrs = (f' colSpan="{cols}"' if cols > 1 else "") + (f' rowSpan="{rows}"' if rows > 1 else "")
            cells.append(f"<{tag}{attrs}>{render_runs(cell, link).strip()}</{tag}>")
        html.append(f"<tr>{''.join(cells)}</tr>")
    head, body = "".join(html[:node.header_rows]), "".join(html[node.header_rows:])
    return ("<table>" + (f"<thead>{head}</thead>" if head else "")
            + (f"<tbody>{body}</tbody>" if body else "") + "</table>")


def _starts_with_original(law: Law) -> bool:
    """Whether the first publication is the law itself, so that the others can stand under it."""
    def words(text: str) -> set[str]:
        return set(re.findall(r"[^\W\d_]{2,}", text))
    first = words(law.history[0].title or "")
    return len(law.history) > 1 and bool(first) and len(first - words(law.title)) <= len(first) // 4


def render_body(law: Law, labels: dict[str, str], link: Callable[[Run], str | None], *,
                nest_history: bool = False, aside: Callable[[str], bool] | None = None) -> str:
    """aside: which notes are left out of the text. They are listed at the end if there is a label "asides"."""
    asides = []
    if aside:
        law, asides = set_aside(law, aside)
    out: list[str] = [f"# {escape(law.title)}", ""]

    def runs(rs: list[Run]) -> str:
        return render_runs(rs, link)

    def table(node: Node, indent: str) -> None:
        if node.spans or any(r.kind == "table" for row in node.rows for cell in row for r in cell):
            out.extend(["", indent + _html_table(node, link), ""])
            return
        width = max(len(r) for r in node.rows)
        rows = [[runs(c).strip() for c in r] + [""] * (width - len(r)) for r in node.rows]
        if not node.header_rows:
            rows.insert(0, [""] * width)
        out.append("")
        for i, row in enumerate(rows):
            out.append(f"{indent}| " + " | ".join(row) + " |")
            if i == 0:
                out.append(f"{indent}|" + " --- |" * width)
        out.append("")

    def provision(node: Node, depth: int) -> None:
        indent = "  " * depth
        if node.kind == "table":
            table(node, indent)
            return
        parts = [f"**{escape(node.number)}**"] if node.number else []
        if node.anchor:
            parts.append(f'<span id="{node.anchor}" />')
        text = runs(node.runs).strip()
        if text:
            parts.append(text if node.number else _guard(text))
        if not parts and not node.children:  # a blank line of a form
            return
        out.append(f"{indent}- " + " ".join(parts))
        for child in node.children:
            provision(child, depth + 1)

    def block(node: Node) -> None:
        anchor = f' <span id="{node.anchor}" />' if node.anchor else ""
        amended = f"\n\n> {labels['amended']}: {escape(node.amended_by)}" if node.amended_by else ""
        if node.kind in ("heading", "section"):
            level = min(1 + node.level + shift, 6) if node.kind == "heading" else min(2 + section_depth[0], 6)
            if node.kind == "heading":
                section_depth[0] = node.level + shift
            title = " ".join(x for x in (escape(node.number or ""), runs(node.title).strip()) if x)
            if title:
                out.append("#" * level + f" {_guard(title)}{anchor}{amended}")
            elif anchor or amended:
                out.append((anchor + amended).strip())
            out.append("")
            if node.runs:
                out.extend([_guard(runs(node.runs).strip()), ""])
            for child in node.children:
                provision(child, 0)
            if node.children:
                out.append("")
        elif node.kind == "table":
            table(node, "")
        else:
            provision(node, 0)
            out.append("")

    # The title is the only heading of the first level: where the parts are as high as it, all go down by one.
    shift = int(any(n.kind == "heading" and not n.level for n in law.body))
    section_depth = [shift]
    for node in law.preamble + law.body:
        block(node)

    if law.adopted:
        out.extend(["---", "", escape(law.adopted), ""])
    if law.signatures:
        out.extend([f"## {labels['signatures']}", ""])
        out.extend(f"- {_guard(escape(s))}" for s in law.signatures)
        out.append("")
    if law.history:
        out.extend([f"## {labels['history']}", ""])
        nested = nest_history and _starts_with_original(law)
        for i, a in enumerate(law.history):
            citation = f"<del>{escape(a.citation)}</del>" if a.struck else escape(a.citation)
            text = " – ".join(x for x in (citation, escape(a.title or "")) if x)
            indent = "  " if nested and i else ""
            out.append(f"{indent}- [{text}]({a.url})" if a.url else f"{indent}- {_guard(text)}")
        out.append("")
    if asides and "asides" in labels:
        out.extend([f"## {labels['asides']}", ""])
        lines = []
        for a in asides:
            words = a.title.split()
            title = escape(" ".join(words[:10]) + ("…" if len(words) > 10 else ""))
            place = f"[{title}](#{a.anchor})" if a.anchor and title else title
            note = re.sub(r"^(?:\\\[|\()(.*?)(?:\\\]|\))[.:,]?$", r"\1", runs([a.note]).strip())
            quoted = f"\"{escape(a.context)}\"" if a.context else ""
            lines.append("- " + _guard(" - ".join(x for x in (": ".join(x for x in (place, quoted) if x), note) if x)))
        out.extend([*dict.fromkeys(lines), ""])
    return re.sub(r"\n{3,}", "\n\n", "\n".join(out)).strip() + "\n"
