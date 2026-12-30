"""Open Law Book source format ("מקור:" pages, Hebrew Wikisource) -> Law.

The format is defined by github.com/hasadna/openlaw-bot (SyntaxLaw.pm). This is an
independent, strict reader of it: any construct it does not know raises
`Unsupported`, so a law is either converted completely or reported as failed.

    @ 7א. title (תיקון: תשמ"ה)     section
    : (א) text  /  :: (1) text     provisions, one colon per level
    :- "term" - meaning            definition
    == title ==                    heading
    [[target|text]]                link
    ((text))                       editorial note; ((text|tip|url)) annotated text
"""
from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, replace
from html import unescape
from urllib.parse import quote

from common.law_model import Amendment, Law, Node, Run, Source, flatten, walk
from israel import parts
from israel.gazette import booklet_url
from israel.tex import linear

HE = "א-ת"
IMAGE_LABEL = "איור"


class Unsupported(ValueError):
    """The source uses a construct this parser does not implement."""


@dataclass
class RawPage:
    title: str
    content: str
    revision: str
    timestamp: str
    page_id: str = ""


# ─── Inline text ─────────────────────────────────────────────────────────────

_ANCHOR_TAG = re.compile(r"\s*<עוגן:?[^>]*>")
# Text that no markup can start in; whitespace before an anchor tag belongs to the tag.
_PLAIN = re.compile(r"(?:[^(\[{<'\s]|\s(?!\s*<עוגן))+")
_TRANSPARENT_TEMPLATES = {"מוקטן", "מוגדל", "מוגדל2", "ממורכז", "ממוכז", "ממרכז", "ממורעז", "שמאל", "לשמאל", "מימין לשמאל", "rtl"}


def _template_end(s: str, i: int) -> int | None:
    depth = 0
    while i < len(s):
        if s[i:i + 2] == "{{":
            depth, i = depth + 1, i + 2
        elif s[i:i + 2] == "}}":
            depth, i = depth - 1, i + 2
            if not depth:
                return i
        else:
            i += 1
    return None


def _wrapped(text: str) -> list[Run]:
    """An operand of a formula: line breaks inside it are only layout."""
    runs = parse_inline(re.sub(r"\s*\{\{ש\}\}\s*", " ", text).strip())
    return [Run("("), *runs, Run(")")]


def _unindented(text: str) -> str:
    """Colons that open a cell only indent it."""
    return re.sub(r"^:+\s+", "", text.strip())


def _left_to_right(runs: list[Run]) -> list[Run]:
    """A formula without Hebrew reads left to right, also inside a Hebrew line."""
    text = flatten(runs)
    if re.search(f"[{HE}]", text) or not re.search(r"\s", text.strip()):
        return runs
    # Such a mark does not reach beyond the end of a line.
    lines = [replace(r, text=r.text.replace("\n", "\u2069\n\u2066")) if r.kind == "text" else r for r in runs]
    return [Run("\u2066"), *lines, Run("\u2069")]


def _template(name: str, args: list[str]) -> list[Run]:
    """Inline meaning of a template; every argument that holds text is kept."""
    name = name.strip()
    if name == "ריק":
        return []
    if name == "ש" and not args:
        return [Run("\n")]
    if name in _TRANSPARENT_TEMPLATES and args:
        return parse_inline(" ".join(args))
    if name == "@" and not args:
        return [Run("@")]
    if name in ("טקסט תחתי", "טקסט עילי ותחתי") and args:  # captions of a line to fill in
        return [*parse_inline("\n".join(a.strip() for a in args if a.strip())), Run(" ")]
    if name in ("משמאל לימין", "ltr", "לועזית") and len(args) == 1:
        return _left_to_right(parse_inline(args[0].strip()))
    if name == "=" and not args:
        return [Run("=")]
    if name in ("דוכיווני", "דוכיווני שווה", "דוכיווני ממורכז", "דוכיווני משולש") and args:
        out: list[Run] = []  # term, foreign term, remark
        for part in filter(None, (_unindented(a) for a in args)):
            out += [Run(" " if part[0] == "(" else " – ")] * bool(out) + parse_inline(part)
        return out
    if name in ("שבר", "sfrac") and len(args) == 2 and all(a.strip() for a in args):
        return [*_wrapped(args[0]), Run(" ÷ "), *_wrapped(args[1])]
    if name == "בלוק" and len(args) == 1:
        return _wrapped(args[0])
    if name == "עמודות" and len(args) == 2:
        return parse_inline(args[1].strip())
    if name in ("טורים שווים", "טורים שווים ממורכז") and args:
        cells = [parse_inline(_unindented(a)) for a in args]
        return [Run("\n"), *(x for k, c in enumerate(cells) for x in ([Run(" – ")] if k else []) + c)]
    raise Unsupported(f"template: {name}")


def _remark_end(s: str, i: int) -> int | None:
    """End index of the ((remark)) opening at i, or None if it is just nested parens."""
    stack: list[int] = []
    pairs: dict[int, int] = {}
    for j in range(i, len(s)):
        if s[j] == "(":
            stack.append(j)
        elif s[j] == ")":
            pairs[stack.pop()] = j
            if not stack:
                break
    if stack or pairs.get(i + 1) != pairs[i] - 1:
        return None
    return pairs[i] + 1


def _split_pipes(s: str) -> list[str]:
    parts, depth, start, i = [], 0, 0, 0
    while i < len(s):
        if s[i:i + 2] in ("[[", "{{"):
            depth, i = depth + 1, i + 2
        elif s[i:i + 2] in ("]]", "}}"):
            depth, i = depth - 1, i + 2
        else:
            if s[i] == "|" and not depth:
                parts.append(s[start:i])
                start = i + 1
            i += 1
    return parts + [s[start:]]


def _append_text(runs: list[Run], text: str) -> None:
    if not text:
        return
    if runs and runs[-1].kind == "text":
        runs[-1].text += text
    else:
        runs.append(Run(text))


def _extend(runs: list[Run], more: list[Run]) -> None:
    for r in more:
        if r.kind == "text":
            _append_text(runs, r.text)
        else:
            runs.append(r)


def parse_inline(s: str) -> list[Run]:
    runs: list[Run] = []
    i = 0
    while i < len(s):
        if m := _PLAIN.match(s, i):
            _append_text(runs, re.sub("&[lg]t;", lambda e: unescape(e[0]), m.group(0)))
            i = m.end()
            continue
        two = s[i:i + 2]
        if two == "((":
            end = _remark_end(s, i)
            if end is None:
                _append_text(runs, "(")
                i += 1
                continue
            parts = [p.strip() for p in _split_pipes(s[i + 2:end - 2])]
            if len(parts) == 1:
                runs.append(Run(kind="note", runs=parse_inline(parts[0])))
            else:
                # Annotated operative text: the hover tip is editorial.
                _extend(runs, parse_inline(parts[0]))
                if parts[1]:
                    runs.append(Run(kind="note", runs=[Run(" ("), *parse_inline(parts[1]), Run(")")]))
            i = end
        elif two == "[[":
            end, nested = s.find("]]", i), s.find("[[", i + 2)
            if 0 <= nested < end:  # the source forgot to close this one: keep its words, unlinked
                if m := re.compile(r"\[\[([^\[\]]*)\](?!\])").match(s, i):
                    _append_text(runs, m.group(1))
                    i = m.end()
                else:
                    i += 2
                continue
            if end < 0:
                # Never closed: keep its words, unlinked.
                i += re.compile(r"\[\[(?:[^\[\]|\n]*\|)?").match(s, i).end() - i
                continue
            if s[end + 2:end + 3] == "]" and s[i + 2:end + 1].count("[") > s[i + 2:end].count("]"):
                end += 1
            target, *text = _split_pipes(s[i + 2:end])
            if m := re.fullmatch(r"(?:קובץ|תמונה|file|image):([^|]+\.(?:png|jpe?g|svg|gif))", target.strip(), re.I):
                # A picture is linked, never dropped silently.
                url = "https://he.wikisource.org/wiki/File:" + quote(m.group(1).strip().replace(" ", "_"))
                runs.append(Run(kind="link", url=url, runs=[Run(IMAGE_LABEL)]))
                i = end + 2
                continue
            if re.match(r"(?:קובץ|תמונה|file|image|קטגוריה):", target, re.I):
                raise Unsupported(f"embedded file or category: {target}")
            label = parse_inline("|".join(text) if text else target)
            # `url` temporarily carries the raw target; resolve_links() replaces it.
            runs.append(Run(kind="link", url=target.strip(), runs=label))
            i = end + 2
        elif two == "{{":
            end = _template_end(s, i)
            if end is None:
                raise Unsupported(f"unclosed template: {s[i:i + 60]}")
            name, *args = _split_pipes(s[i + 2:end - 2])
            _extend(runs, _template(name, args))
            i = end
        elif s.startswith("<s>", i):
            end = s.find("</s>", i)
            if end < 0:
                raise Unsupported("strike-through spanning several lines")
            runs.append(Run(kind="struck", runs=parse_inline(s[i + 3:end])))
            i = end + 4
        elif m := re.compile(r"<(sub|sup)>([^<>]*)</\1>").match(s, i):
            runs.append(Run(flatten(parse_inline(m.group(2))), kind=m.group(1)))
            i = m.end()
        elif m := _ANCHOR_TAG.match(s, i):
            i = m.end()
        elif m := re.compile(r"<br ?/?>").match(s, i):
            _append_text(runs, "\n")
            i = m.end()
        elif m := re.compile(r"</?[^\W\d][^<>\n]*>").match(s, i):
            raise Unsupported(f"tag: {s[i:i + 40]}")
        elif m := re.compile(r"'{2,3}").match(s, i):
            i = m.end()  # bold/italic: presentation only
        elif m := re.compile(r"\[(https?://[^\s\]]+) ([^\]]+)\]").match(s, i):
            runs.append(Run(kind="link", url=m.group(1), runs=parse_inline(m.group(2))))
            i = m.end()
        else:
            _append_text(runs, s[i])
            i += 1
    return runs


# ─── Blocks ──────────────────────────────────────────────────────────────────

_FIX = re.compile(r"\s*\((?:תיקון|תקון|תיקונים):\s*((?:[^()]|\([^()]*\))*)\)")
_SECTION_NUMBER = re.compile(r"(\d\S*?\.|[^\s.()]+\.|\([^()\s]*\))(?=\s|$)")
_LINE_NUMBER = re.compile(rf"(\"?(?:\([^()\s]{{1,6}}\))+|\d+(?:\.\d+)*[{HE}]?\.|[{HE}]{{1,2}}\d?\.)(?=\s|$)")
_CELL_ATTRS = re.compile(r"^\s*(?:(?:[\w-]+=\"[^\"]*\"\s*)+(?:\|(?!\|))?"
                         r"|(?:[\w-]+=(?:\"[^\"]*\"|[\w%]+)\s*)+\|(?!\|))")
_NESTED = "\ue000"  # stands for a table inside a cell while the cell is read
_SPAN = re.compile(r"\b(col|row)span=\"?(\d+)\"?")


def _take_fix(s: str) -> tuple[str, str | None]:
    fixes = [f.strip() for f in _FIX.findall(s)]
    return _FIX.sub("", s).strip(), ", ".join(fixes) or None


def _table_end(lines: list[str], i: int) -> int:
    """Index of the line that closes the table whose content starts at line i."""
    depth = 1
    for k in range(i, len(lines)):
        s = lines[k].strip()
        depth += bool(re.match(r":*\s*\{\|", s)) - s.startswith("|}")
        if not depth:
            return k
    raise Unsupported("unclosed table")


def _cell(text: str, nested: list[Node]) -> list[Run]:
    first, *rest = re.sub(r"(^|\{\{ש\}\})((?:\s*<עוגן[^>]*>)*\s*):+\s*", r"\1\2", text).split(_NESTED)
    runs = parse_inline(first)
    for part in rest:
        runs += [Run(kind="table", table=nested.pop(0)), *parse_inline(re.sub(r"^(?:\{\{ש\}\})+", "", part))]
    return runs


def _parse_table(lines: list[str]) -> Node:
    node = Node("table")
    row: list[str] | None = None
    raw: list[tuple[bool, list[str]]] = []
    nested: list[Node] = []  # in the order of their marks in the text
    i = 0
    while i < len(lines):
        s = lines[i].strip()
        i += 1
        if re.match(r":*\s*\{\|", s):
            end = _table_end(lines, i)
            if not row:
                raise Unsupported(f"nested table: {s[:50]}")
            nested.append(_parse_table(lines[i:end]))
            row[-1] += _NESTED
            i = end + 1
        elif m := re.match(r"\|-+\s*(?=\|\|)", s):  # cells typed on the separator line itself
            row = [""]
            raw.append((False, row))
            row.extend(s[m.end() + 2:].split("||"))
        elif s.startswith("|-"):
            row = None
        elif s[:1] in "|!" and s:
            header = s[0] == "!"
            if row is None:
                row = []
                raw.append((header, row))
            row.extend(re.split(r"!!|\|\|", s[1:]) if header else s[1:].split("||"))
        elif s and row:
            row[-1] += "{{ש}}" + re.sub(r"^:+\s*", "", s)
        elif s:
            raise Unsupported(f"table content: {s[:50]}")
    for header, cells in raw:
        for c, cell in enumerate(cells):
            attrs = _CELL_ATTRS.match(cell)
            span = {k: int(n) for k, n in _SPAN.findall(attrs.group(0))} if attrs else {}
            if re.search(r"(?:col|row)span", _CELL_ATTRS.sub("", cell)):
                raise Unsupported(f"merged cell: {cell[:50]}")
            if span:
                node.spans.append([len(node.rows), c, span.get("col", 1), span.get("row", 1)])
        node.rows.append([_cell(_CELL_ATTRS.sub("", c).strip(), nested) for c in cells])
        if header and node.header_rows == len(node.rows) - 1:
            node.header_rows += 1
    ragged = not node.header_rows and all(down == 1 for *_, down in node.spans)
    if node.spans and not ragged:  # rows that only end at different places move no value
        for span in node.spans:  # as in HTML, a cell cannot reach below its table
            span[3] = min(span[3], len(node.rows) - span[0])
        _check_grid(node)
    return node


def _check_grid(node: Node) -> None:
    """Merged cells must still fit the columns, or values would shift to a wrong one."""
    spans = {(r, c): (cols, rows) for r, c, cols, rows in node.spans}
    widths = [0] * len(node.rows)
    for r, row in enumerate(node.rows):
        for c in range(len(row)):
            cols, rows = spans.get((r, c), (1, 1))
            for k in range(r, r + rows):
                widths[k] += cols
    usual = max(set(widths), key=widths.count)
    if node.header_rows and node.header_rows < len(widths) and all(not c for w, row in zip(widths, node.rows) if w > widths[node.header_rows - 1] for c in row[-1:]):
        usual = widths[node.header_rows - 1]
    for r, row in enumerate(node.rows):
        while widths[r] > usual and row and not row[-1] and (r, len(row) - 1) not in spans:  # blank, and beyond the table
            row.pop()
            widths[r] -= 1
        # HTML shows cells missing at the end of a row as blank. A last cell that reaches too far
        # moves nothing either, but over a heading it would leave the columns below it unclear.
        excess = widths[r] - usual
        reaches_out = 0 < excess < spans.get((r, len(row) - 1), (1, 1))[0]
        if r < node.header_rows and len(row) > 1 and excess or excess > 0 and not reaches_out:
            raise Unsupported(f"merged cells leave uneven rows: {widths}")


_COLUMNS_ROW = re.compile(
    r"(?:(?P<at>@)\s*(?:<עוגן[^>]*>\s*)?(?P<number>[^\s.():]+\.|\([^()\s]+\))?\s*"
    r"(?P<fix>\((?:תיקון|תקון|תיקונים):.*?\)(?=\s*:))?\s*)?"
    r"(?P<marks>:+)\s*(?P<item>\([^()\s]{1,6}\)|\d+\.)?\s*"
    r"\{\{\s*טורים שווים(?P<head> ממורכז)?\s*(?=\|)")


@dataclass
class _Row:
    top: bool
    depth: int
    header: bool
    number: str
    cells: list[list[Run]]


def _columns_row(text: str) -> _Row | None:
    """One row of the side-by-side layout templates, or None if they are used inside a sentence."""
    m = _COLUMNS_ROW.match(text)
    if not m or _template_end(text, text.index("{{")) != len(text):
        return None
    cells = [parse_inline(_unindented(re.sub(r"\s*\n:*\s*", "\n", c))) for c in _split_pipes(text[m.end() + 1:-2])]
    if m["fix"]:
        cells[0].append(Run(kind="note", runs=[Run(" " + m["fix"].strip())]))
    is_form = re.search(r"\.{5}|_{5}", text)  # dotted lines to sign on, not a header
    return _Row(bool(m["at"]), len(m["marks"]), bool(m["head"]) and not is_form,
                m["number"] or m["item"] or "", cells)


def _columns_table(rows: list[_Row]) -> Node:
    numbered = any(r.number for r in rows)
    return Node("table", header_rows=int(rows[0].header),
                rows=[[[Run(r.number)] if r.number else []] * numbered + r.cells for r in rows])


def _lay_out(text: str) -> str:
    """Rewrite layout that shares a line with a provision so that it stands on its own line."""
    # "@ 3. title : {|" and ":: (2) {|": the table follows its provision.
    text = re.sub(r"^(@.*?)\s*:\s*\{\|", r"\1\n: {|", text, flags=re.M)
    text = re.sub(r"^(:+[ \t]*[^\s:{][^{\n]*?)[ \t]*\{\|", r"\1\n{|", text, flags=re.M)
    # {{דוכיווני שווה | :- "term" - meaning | (translation)}}
    text = re.sub(r"^(:+)[ \t]*\{\{(דוכיווני[^|{}]*)\|[ \t]*:-[ \t]*", r"\1- {{\2|", text, flags=re.M)
    text = re.sub(r"<לוח_השוואה>[ \t]*\n(.*?)\n</(?:לוח_השוואה)?>", _comparison_table, text, flags=re.S)
    # {{עמודות|3|a {{ש}} b}} only lays a list out in columns: one provision per item.
    out, i = [], 0
    for m in re.finditer(r"^(@[^\n{]*?(?=:))?(:*)[ \t]*(?=\{\{עמודות\|)", text, re.M):
        end = _template_end(text, m.end())
        if m.start() < i or end is None or text[end:end + 1] not in ("", "\n"):
            continue
        items = _split_items(_split_pipes(text[m.end() + 2:end - 2])[-1])
        out += [text[i:m.start()], (m[1] + "\n") if m[1] else "",
                "\n".join(f"{m[2] or ':'} {item}" for item in items)]
        i = end
    return "".join(out) + text[i:]


def _comparison_table(m: re.Match) -> str:
    rows = "\n|-\n".join("| " + " || ".join(c.strip() for c in _split_pipes(line))
                         for line in m[1].split("\n") if line.strip())
    return "{|\n" + rows + "\n|}"


def _split_items(s: str) -> list[str]:
    """Split at line breaks that are not inside a nested template."""
    out, depth, start, i = [], 0, 0, 0
    while i < len(s):
        if not depth and (s.startswith("{{ש}}", i) or s[i] == "\n"):
            out.append(s[start:i])
            i += 5 if s[i] == "{" else 1
            start = i
        else:
            two = s[i:i + 2]
            depth += (two == "{{") - (two == "}}")
            i += 2 if two in ("{{", "}}") else 1
    return [x.strip() for x in out + [s[start:]] if x.strip()]


class _Builder:
    def __init__(self) -> None:
        self.nodes: list[Node] = []
        self.stack: list[tuple[int, Node]] = []
        self.section: Node | None = None

    def top(self, node: Node) -> None:
        self.nodes.append(node)
        self.stack = []
        self.section = node if node.kind == "section" else None

    def child(self, depth: int, node: Node) -> None:
        while self.stack and self.stack[-1][0] >= depth:
            self.stack.pop()
        if self.stack:
            self.stack[-1][1].children.append(node)
        elif self.section:
            self.section.children.append(node)
        else:
            self.nodes.append(node)
        if node.kind != "table":  # what follows a table belongs to the provision around it
            self.stack.append((depth, node))

    def attach(self, node: Node) -> None:
        """An unindented table belongs to the provision above it and does not end it."""
        if self.stack:
            self.stack[-1][1].children.append(node)
        elif self.section:
            self.section.children.append(node)
        else:
            self.nodes.append(node)


def _heading(line: str) -> Node:
    m = re.fullmatch(r"(={1,6})\s*(.*?)\s*\1", line)
    if not m:
        raise Unsupported(f"heading: {line[:60]}")
    title, fix = _take_fix(m.group(2))
    return Node("heading", title=parse_inline(title), amended_by=fix, level=len(m.group(1)) - 1)


def _provision(marks: str, text: str) -> tuple[int, Node]:
    text = text.strip()
    node = Node("definition" if marks.endswith("-") else "paragraph")
    if m := _LINE_NUMBER.match(text):
        node.number, text = m.group(1), text[m.end():].strip()
    elif m := re.match(r"(\S{1,8}) ?\(\(\.?\)\)", text):  # explicit "this is a number" mark
        node.number, text = m.group(1), text[m.end():].strip()
    node.runs = parse_inline(text)
    return marks.count(":"), node


def parse_blocks(text: str) -> list[Node]:
    b = _Builder()
    lines = _lay_out(text).split("\n")
    rows: list[_Row] = []

    def finish_columns() -> None:
        if rows:
            table = _columns_table(rows)
            if rows[-1].top:
                b.top(table)
            else:
                b.child(rows[0].depth, table)
            rows.clear()

    i = 0
    while i < len(lines):
        line = lines[i].strip()
        i += 1
        if not line or re.fullmatch(r"-{3,}|—", line):
            continue
        if _COLUMNS_ROW.match(line):
            j, whole = i, line
            while whole.count("{{") > whole.count("}}") and j < len(lines):
                whole += "\n" + lines[j].strip()
                j += 1
            if row := _columns_row(whole):
                if rows and (len(row.cells) != len(rows[0].cells) or row.header
                             or not row.top and (rows[-1].top or row.depth != rows[-1].depth)):
                    finish_columns()
                rows.append(row)
                i = j
                continue
        finish_columns()
        if not re.match(r":*\s*\{\|", line):
            while line.count("{{") > line.count("}}") and i < len(lines):  # a template over several lines
                line += "{{ש}}" + lines[i].strip().lstrip(": ")
                i += 1
            line = re.sub(r"(\{\{[^{}|]*\||\{\{ש\}\}\|)\s*:+\s*", r"\1", line)
        if m := re.match(r"(:*)\s*\{\|", line):
            start = i
            i = _table_end(lines, i)
            table = _parse_table(lines[start:i])
            if m.group(1):
                b.child(len(m.group(1)), table)
            else:
                b.attach(table)
            i += 1
        elif line.startswith("="):
            b.top(_heading(line))
        elif line.startswith("@"):
            head, inline = line[1:].strip(), None
            if m := re.match(r"(.*?)(?:^|\s)(:+-?)(?:\s+(.*))?$", head):
                head, inline = m.group(1).strip(), (m.group(2), m.group(3) or "")
            head, fix = _take_fix(_ANCHOR_TAG.sub("", head))
            node = Node("section", amended_by=fix)
            if m := _SECTION_NUMBER.match(head):
                node.number, head = m.group(1), head[m.end():].strip()
            elif re.fullmatch(r"\d\S*", head):
                node.number, head = head, ""
            node.title = parse_inline(head)
            b.top(node)
            if inline:
                b.child(*_provision(*inline))
        elif m := re.match(r"(:+-?)(.*)", line):
            b.child(*_provision(m.group(1), m.group(2)))
        elif m := re.match(r"\*\s+(.+)", line):  # an item of a list in a form
            b.child(*_provision(":", "• " + m.group(1)))
        elif line[0] in "|!*#;<{" and not line.startswith("{{"):
            raise Unsupported(f"line: {line[:60]}")
        else:
            b.child(1, Node("paragraph", runs=parse_inline(line)))
    finish_columns()
    return b.nodes


# ─── Anchors and links ───────────────────────────────────────────────────────

def _bare(number: str) -> str:
    return re.sub(rf"[^\d{HE}A-Za-z.-]", "", number).strip(".")


def assign_anchors(nodes: list[Node]) -> None:
    """section-7א in the law itself, schedule-2-section-1 inside its second schedule."""
    prefix, schedules, headings = "", 0, 0
    seen: dict[str, int] = {}
    for node in nodes:
        if node.kind == "heading":
            headings += 1
            node.anchor = f"part-{headings}"
            if node.level <= 1:
                if re.match(r"ה?תוספת", flatten(node.title)):
                    schedules += 1
                    prefix = f"schedule-{schedules}-"
                else:
                    prefix = ""
        elif node.kind == "section" and node.number:
            anchor = f"{prefix}section-{_bare(node.number)}"
            seen[anchor] = seen.get(anchor, 0) + 1
            node.anchor = anchor if seen[anchor] == 1 else f"{anchor}-{seen[anchor]}"
            _anchor_provisions(node.children, node.anchor, [], set())


_PIECES = re.compile(r"\(([^()\s]{1,6})\)")


def _anchor_provisions(nodes: list[Node], section: str, around: list[str], seen: set[str]) -> None:
    """section-7א_ב_1 for section 7א(ב)(1). Not inside a definition, whose paragraphs are cited by its name."""
    for node in nodes:
        if node.kind == "definition":
            continue
        path = around
        if node.number and re.fullmatch(r"\"?(?:\([^()\s]{1,6}\))+", node.number):
            pieces = _PIECES.findall(node.number)
            path = around + pieces
            anchor = "_".join([section, *path])
            if anchor not in seen and re.fullmatch(r"[\w.-]+", anchor):
                seen.add(anchor)
                node.anchor = anchor
            # "(ב)(1)" opens (ב): the (2) that stands under it is (ב)(2).
            if len(pieces) > 1 and any(c.number and c.number[1:2].isdigit() == pieces[-1][0].isdigit()
                                       for c in node.children):
                path = path[:-1]
        _anchor_provisions(node.children, section, path, seen)


def nearest_anchor(wanted: str | None, anchors: set[str]) -> str | None:
    """The provision itself, or else the first one in it ("(ב)(1)" for (ב)), or else the closest one around it."""
    while wanted:
        if wanted in anchors:
            return wanted
        if "_" in wanted and f"{wanted}_1" in anchors:
            return f"{wanted}_1"
        if "_" in wanted and f"{wanted}_א" in anchors:
            return f"{wanted}_א"
        wanted = wanted.rpartition("_")[0]
    return None


def title_key(title: str) -> str:
    """Compare law titles regardless of year, dashes, quotes and '[נוסח משולב]'."""
    t = re.sub(r"[־–—‒―]", "-", title)
    t = re.sub(r"\[(?:נוסח|פקודה)[^\]]*\]", "", t)
    t = re.sub(r",?\s*\(?ה?תש[^\s,]*?\s*-\s*\d{4}\)?|,\s*(?:מס'\s*\d+\s*לשנת\s*)?\d{4}", "", t)
    t = re.sub(r"[\"'׳״”“„’‘]", "", t)
    return re.sub(r"\s+", " ", t).strip(" ,.")


_NUM = rf"\d++(?:[{HE}]++\d*+[{HE}]*+)?+(?:\.\d++[{HE}]?+)*+"
_ITEMS = r"(?:\s*\([^()]*\))*+"
# "2(א) או (ב)", "111 עד 113", "103 סיפה": it leads to the first section.
_REST = rf"(?:\s*(?:או|עד|,|ו?[-–—־]|ו(?=\())\s*(?={_NUM}|\()(?:{_NUM})?{_ITEMS}|,?\s+[רס]י[שפ][הא])*"
_JOINED = r"(?:או\s+|ו[-–—־]\s*)?"
# 'בפסקה (1) להגדרה "פעיל טרור" שבסעיף 2א'
_TERM = r"(?:(?:\S+ (?:\([^()\s]*\)(?: (?:או|עד) | ו-)?)+ )?[ובלמכשה]*הגדר(?:ה|ת|ות) [\"״”][^\"״”]{1,60}[\"״”] (?=[ובלמכשה]*(?:סעיף|תקנה) ))?"
_SECTION_REF = re.compile(rf"^{_JOINED}{_TERM}[ובלמכשה]*סעי(?:ף|פים|פי)\s+({_NUM}{_ITEMS})(?=\s|$)")
_NUMBER_REF = re.compile(rf"^{_JOINED}({_NUM}{_ITEMS}){_REST}\s+(?=ל(?:חוק|פקוד|תקנו|צו\b|כללי))")
_LAW_REF = re.compile(r"(?:^|\s)[ובלמכשה]*?((?:חוק|פקודת|תקנות|צו|תקנון|כללי|נוהל)(?:[\s:־-].*)?)$")


def link_target(raw: str, label: str) -> tuple[str | None, str | None]:
    """(law title or None for 'this law', section or None); (None, None) = unknown. Section 7(ב)(1) is "7_ב_1"."""
    ref = raw
    if raw in ("", "+") or raw.startswith("=") or raw.endswith("="):
        ref = "" if raw == "+" else label
    section = _SECTION_REF.match(ref) or _NUMBER_REF.match(ref)
    number = section and "_".join([re.match(_NUM, section[1])[0], *_PIECES.findall(section[1])])
    law = _LAW_REF.search(ref)
    if law and re.fullmatch(r"(?:חוק|חוק[־-]יסוד|פקודה)(?: זה| זו)?", law.group(1).strip()):
        return None, number if section and law.group(1).endswith("זה") else None
    if law:
        return law.group(1).strip(), number
    if section and section.end() == len(ref):
        return None, number
    return None, None


# Files that the source names by a wrong number, so that the address does not open -> the file that the Knesset's own
# register names for the same publication (KNS_Bill, KNS_Law; checked 2026-12-30).
_MISNAMED = {
    "0:56267": "0:562676", "3:2101077": "3:210107", "8:289606": "8:208532", "10:10912219": "25:10912219",
    "12:12199533": "25:12846927", "18:499139": "18:491139", "25:1052354": "25:10523544",
    "25:11072071": "25:11073802", "25:9913658": "25:9914119",
}


def reshumot_url(ref: str) -> str | None:
    ref = _MISNAMED.get(ref.strip(), ref.strip())
    if m := re.fullmatch(r"(\d+):(\d+)", ref):
        return f"https://fs.knesset.gov.il/{m[1]}/law/{m[1]}_lsr_{m[2]}.pdf"
    if m := re.fullmatch(r"(ec|vn):(\d+):(\d+)", ref):
        return f"https://fs.knesset.gov.il/{m[2]}/law/{m[2]}_lsr_{m[1]}_{m[3]}.pdf"
    if m := re.fullmatch(r"(fr|nv):(\d+):(\d+)", ref):
        return f"https://fs.knesset.gov.il/{m[2]}/law/{m[2]}_ls_{m[1]}_{m[3]}.pdf"
    return ref if re.match(r"https?://", ref) else None


def link_runs(runs: list[Run]):
    for r in runs:
        if r.kind == "link":
            yield r
        yield from link_runs(r.runs)
        for cell in (c for row in r.table.rows for c in row) if r.table else ():
            yield from link_runs(cell)


def all_runs(nodes: list[Node]):
    for node in walk(nodes):
        yield node, node.title
        yield node, node.runs
        for row in node.rows:
            for cell in row:
                yield node, cell


def _year(text: str) -> str | None:
    m = re.search(r"תש[^\s,]*\s*[-–—־]\s*(\d{4})|,\s*(\d{4})$", text)
    return (m[1] or m[2]) if m else None


def _other_law(reference: str, title: str | None) -> bool:
    """Same name, clearly different year: a predecessor or another annual law."""
    a, b = _year(reference), _year(title or "")
    return bool(a and b and abs(int(a) - int(b)) > 1)


_OWN_REF = re.compile(rf"{_JOINED}{_TERM}(?:[ובלמכשה]*(?:תקנה|תקנות|כלל|כללים|סעיף|סעיפים|אמת מידה|אמות מידה)\s+)?"
                      rf"({_NUM}{_ITEMS}){_REST}")
_NAMED_REF = re.compile(r"(.*?)\s*ל(חוק|פקודה)$")
_NAMING = re.compile(r"\s*\((?:להלן|בתקנות אלה|בצו זה|בחוק זה)\s*[-–—:]?\s*[\"״]?([^\"״()]+?)[\"״]?\)")


def _spelled(section: str) -> str:
    number, *pieces = section.split("_")
    return number + "".join(f"({p})" for p in pieces)


def _same_text(reference: str, title: str) -> bool:
    """Whether section 5 of the one is section 5 of the other: a new name, not a new law."""
    kinds = [re.split(r"[\s־-]", t.strip())[0] for t in (reference, title)]
    return kinds[0] == kinds[1] and not _other_law(reference, title)


def _part(raw: str, label: str) -> str | None:
    """The part of a law in "[[+#פרק ז סימן ב|סימן ב']]" or "[[+|פרק ז']]"."""
    return next((t for t in (raw[1:].lstrip("#").strip(), label.strip()) if parts.reference(t)), None)


def _name_the_previous_law(texts: list[list[Run]]) -> None:
    """[[-|סעיף 5]] is section 5 of the law that was cited last."""
    previous = None
    for run in (r for runs in texts for r in link_runs(runs)):
        raw, label = (run.url or "").strip(), flatten(run.runs)
        if re.match(r"-(?:#|$)", raw):
            own = re.sub(r"^ה(?=סעי)", "", label.strip())
            if previous and (m := _OWN_REF.fullmatch(own)):
                run.url = f"סעיף {m[1]} ל{previous}"
            elif previous and (part := _part(raw, label)):
                run.url = f"{part} ל{previous}"
        elif not raw.startswith("+"):
            title = link_target(raw, label)[0]
            named = re.search(r"(?:^|[\s=])[ובלמכשה]*(?:חוק|פקודה|תקנות)(?!\s+(?:זה|זו|אלה))", raw or label)
            if title or named:  # a law that is only called "the law" is not known here
                previous = title


def spell_out_references(law: Law) -> None:
    """A text cites a law by a short name it has defined. Rewrite such raw targets in full.

    "[[+|סעיף 14ו]] [[=החוק|לחוק X]]" and later "[[בסעיף 14ה לחוק]]" all mean law X, and so does
    "[[סעיף 7ג לחוק המימון]]" after "[[=חוק המימון|לחוק מימון מפלגות]]" or "[[לחוק מימון מפלגות]] (להלן - חוק המימון)".
    A name that is given again, to another law, has its new meaning from there on. That holds for the names marked in
    the source ("="). They go before names in the text alone, which are often those of a form and its own terms; such
    a name is not used if it was given to two laws.
    """
    marked: dict[str, list[tuple[tuple[int, int], str]]] = {}  # short name -> [(place, law)]
    in_text: dict[str, dict[str, str]] = {}
    texts = [runs for _, runs in all_runs(law.preamble + law.body)]
    _name_the_previous_law(texts)
    for number, runs in enumerate(texts):
        following = None  # the law named by the next link of the sentence
        for i in range(len(runs) - 1, -1, -1):
            run = runs[i]
            if run.kind != "link":
                continue
            raw, label = (run.url or "").strip(), flatten(run.runs)
            if re.match(r"\+(?:#|$)", raw):
                if following and (m := _OWN_REF.fullmatch(re.sub(r"^ה(?=סעי)", "", label.strip()))):
                    run.url = f"סעיף {m[1]} ל{following}"
                elif following and (part := _part(raw, label)):
                    run.url = f"{part} ל{following}"
                continue
            title = link_target(raw, label)[0]
            following = title
            tail = runs[i + 1].text if i + 1 < len(runs) else ""
            # A link that leads to another law than the one it names, such as its later version, defines nothing.
            said = link_target("", label)[0]
            if not title or said and not raw.startswith("=") and title_key(said) != title_key(title):
                continue
            if raw.startswith("="):
                marked.setdefault(title_key(raw[1:]), []).append(((number, i), title))
            if m := _NAMING.match(tail):
                in_text.setdefault(title_key(m[1]), {}).setdefault(title_key(title), title)

    def meaning(name: str, place: tuple[int, int]) -> str | None:
        if given := sorted(marked.get(name, [])):
            return next((title for at, title in reversed(given) if at <= place), given[0][1])
        laws = list(in_text.get(name, {}).values())
        return laws[0] if len(laws) == 1 else None

    for number, runs in enumerate(texts):
        for i, top in enumerate(runs):
            for run in link_runs([top]):
                raw = (run.url or "").strip()
                if m := _OWN_REF.fullmatch(raw):
                    run.url = f"סעיף {m[1]}"
                elif (m := _NAMED_REF.fullmatch(raw)) and (full := meaning(f"ה{m[2]}", (number, i))):
                    run.url = f"{m[1]} ל{full}".strip()
                elif not raw.startswith(("=", "+")):
                    title, section = link_target(raw, flatten(run.runs))
                    full = title and meaning(title_key(title), (number, i))
                    if full and title_key(full) != title_key(title):
                        run.url = f"סעיף {_spelled(section)} ל{full}" if section else full


def own_headings(law: Law) -> list[parts.Heading]:
    return parts.headings([(n.level, flatten(n.title), n.anchor or "") for n in law.body if n.kind == "heading"])


def resolve_links(law: Law, law_ids: dict[str, str], pages: dict[str, str],
                  full_titles: dict[str, str] | None = None,
                  headings_of: Callable[[str], list[parts.Heading]] = lambda law_id: [],
                  on_site: Callable[[str], tuple[str, list[parts.Heading]] | None] = lambda url: None) -> None:
    """Turn raw targets into law/section/url. Anything uncertain becomes plain text.

    law_ids: title_key -> id of a law in our corpus; pages: title_key -> external URL;
    full_titles: id -> title with its year; headings_of: id -> the headings of that law;
    on_site: external URL -> title and headings of the page that has this text here, such as a law with a new name.
    """
    own = title_key(law.title)
    anchors = {n.anchor for n in walk(law.body) if n.anchor}
    prefix = ""
    mine = own_headings(law)
    paths = {h.anchor: h.path for h in mine}
    here: list[tuple[int, tuple, str | None]] = []  # the open headings
    nodes = law.preamble + law.body
    for position, node in enumerate(nodes):
        if node.kind == "heading":
            here = [h for h in here if h[0] < node.level] + [(node.level, paths.get(node.anchor or "", ()), node.anchor)]
        if node.kind == "heading" and node.level <= 1:
            following = nodes[position + 1:]
            nxt = next((n.anchor for n in following if n.kind == "section" and n.anchor), "")
            prefix = nxt[:nxt.index("section-")] if re.match(r"ה?תוספת", flatten(node.title)) and nxt else ""
        for _, runs in all_runs([node]):
            for run in link_runs(runs):
                raw, run.url = run.url or "", None
                if url := reshumot_url(raw):
                    run.url = url
                    continue
                label = flatten(run.runs)
                title, section = link_target(raw, label)
                part = None if section else _cited_part(raw, label, title)
                key = title_key(title) if title else own
                known = law.title if key == own else (full_titles or {}).get(law_ids.get(key, ""))
                if title and _other_law(title, known):
                    pass
                elif title and key != own:
                    if key in law_ids:
                        run.law = law_ids[key]
                        run.section = f"section-{section}" if section else \
                            part and parts.find(part, headings_of(run.law))
                    else:
                        run.url = pages.get(key)
                        if run.url and (page := on_site(run.url)) and _same_text(title, page[0]):
                            run.section = f"section-{section}" if section else part and parts.find(part, page[1])
                elif section and f"section-{(number := section.split('_')[0])}" in anchors \
                        and not (prefix and f"{prefix}section-{number}" in anchors):
                    run.section = nearest_anchor(f"section-{section}", anchors)
                elif part:
                    found = parts.find(part, mine, next((p for _, p, _ in reversed(here) if p), ()))
                    run.section = found if found not in {h[2] for h in here} else None  # the reader is there
                if not (run.url or run.law or run.section):
                    run.kind = "text"


def _cited_part(raw: str, label: str, title: str | None) -> list | None:
    text = label if raw.startswith("=") or raw.endswith("=") else raw or label
    if title:
        text = text[:text.rfind(title)] if title in text else ""
        text = re.sub(r"\s[ובלמכשה]*$", "", text)
    else:
        text = re.sub(r"\s+ל?(?:חוק|פקודה|תקנות|צו)\s+(?:זה|זו|אלה)$", "", text)
    return parts.reference(text)


def referenced_titles(law: Law) -> set[str]:
    out = set()
    for _, runs in all_runs(law.preamble + law.body):
        for run in link_runs(runs):
            title, _ = link_target(run.url or "", flatten(run.runs))
            if title:
                out.add(title)
    return out


# ─── Whole page ──────────────────────────────────────────────────────────────

def parse_history(text: str) -> list[Amendment]:
    """((ס"ח תשי"ח, 69|title|3:208441)); ((158|title|..)) -- a bare page repeats the volume."""
    out: list[Amendment] = []
    if "((" not in text:  # ק"ת תשע"א, 1287; תשע"ג, 374
        return [Amendment(c) for part in text.split(";") if (c := flatten(parse_inline(part)).strip(" .\n"))]
    volume = series = ""
    i = 0
    while (i := text.find("((", i)) >= 0:
        end = _remark_end(text, i)
        if end is None and (m := re.compile(r"\)\)(?=[.,;\s]|$)").search(text, i)):
            end = m.end()  # a bracket inside the title was never closed
        if end is None:
            raise Unsupported(f"history entry: {text[i:i + 60]}")
        citation, *rest = [p.strip() for p in _split_pipes(text[i + 2:end - 2])]
        runs = parse_inline(citation)
        citation = flatten(runs)
        if m := re.match(r"[^,]*תש[^,\s]*", citation):
            volume = m.group(0)
            series = re.match(r"(.*?)\s*תש", volume).group(1) or series  # a year alone continues the series
        elif re.match(r"\D+\d{4},", citation):
            volume = series = ""  # the gazette of the Mandate
        elif volume:
            citation = f"{volume}, {citation}"
        title = flatten(parse_inline(rest[0])) if rest else None
        year = re.search(r"תש\S*$", volume)
        url = reshumot_url(rest[1]) or (year and booklet_url(f"{series} {year[0]}", rest[1])) if len(rest) > 1 else None
        out.append(Amendment(citation, title, url or None,
                             struck=bool(runs) and all(r.kind == "struck" for r in runs)))
        i = end
    return out


@dataclass
class Sections:
    title: str
    law_id: str
    last_amendment: str | None
    history: str
    preamble: str
    body: str
    adopted: str | None
    signatures: str


def _formula(tex: str) -> str:
    """A TeX formula as plain text, marked to read from left to right."""
    try:
        # The source has "\times" typed as a tab and "imes".
        out = linear(re.sub(r"\t(?=imes|ext|frac)", r"\\t", tex)).replace("|", "∣")
    except ValueError as e:
        raise Unsupported(f"formula: {tex} ({e})") from None
    if "{{" in out or "}}" in out:
        raise Unsupported(f"formula: {tex}")
    # "((" and "[[" would read as a note and a link.
    out = re.sub(r"\(\(", lambda m: "((" if _remark_end(out, m.start()) is None else "( (", out.replace("[[", "[ ["))
    return f"\u2066{out}\u2069" if re.search(r"\s", out) else out


def _tidy(text: str) -> str:
    """Remove marks that carry no text, and mend slips of the source."""
    text = re.sub(r"<wbr ?/?>|<nowiki></nowiki>|\{\{(?:עמודות-(?:התחלה|סוף)(?:\|[^{}]*)?|סוף|-)\}\}", "", text)
    text = re.sub(r"^<br ?/?>[ \t]*$", "", text, flags=re.M).replace("</br>", "<br>").replace("&nbsp;", " ")
    text = re.sub(r"&(?!lt;|gt;|amp;)(?:[a-z]+|#\d+);", lambda m: unescape(m[0]), text)
    text = re.sub(r"(?<=\[\[)https?://[^|\[\]\n]+(?=\|)", lambda m: m[0].strip().replace(" ", "%20"), text)
    text = re.sub(r"\|\s*(?:רוחב|יישור|גודל|כיוון)=[^|{}\n]*(?=\||\}\})", "", text)
    text = re.sub(r"(\{\{[^{}|\n]+\|)1=", r"\1", text.replace("{{טור לשמאל", "{{טורים שווים"))
    text = re.sub(r"</?(?:center|big)>", "", text)
    text = re.sub(r"^(?!.*<s>)(.*)</s>", r"\1", text, flags=re.M)
    text = re.sub(r"</sup>(\w+)<sup>(?=\}\})", r"<sup>\1</sup>", text)
    text = re.sub(r"[ \t]*<hr ?/?>[ \t]*", "{{ש}}", text)
    text = re.sub(r"^<מידע נוסף[^>]*>\s*$", "", text, flags=re.M)
    text = re.sub(r"(\{\{עמודות\|\d+\|)\s*style=[^|{}\n]*\|", r"\1", text)
    text = re.sub(r'\b((?:width|colspan|rowspan)="\d+%?)(?=\s*\|)', r'\1"', text)
    text = re.sub(r"\{\{עמודות\|\d+\|\s*(\{\|(?:(?!\{\|).)*?\n\|\})\s*\}\}", r"\1", text, flags=re.S)
    text = re.sub(r"^\|-+[^|\n]*$", "|-", text, flags=re.M)  # style of a row
    text = re.sub(r"^(@ ?\d+)\(\((\w+)\)\)\.", r"\1\2.", text, flags=re.M)
    text = re.sub(r"\(\((\w+) \)\)(?=\w)", r"((\1)) ", text)
    text = re.sub(r"\{\{טורים2\|\s*תוכן=", "{{עמודות|2|", text)
    text = re.sub(r"\(\((מוקטן\|[^{}\n]{0,40}\}\})", r"{{\1", text)
    text = re.sub(r"\b((?:col|row)span=\"\d+):\s*\|", r'\1" |', text)
    text = re.sub(r"(<su[bp]>[^<>\n]*</su[bp])(?!>)", r"\1>", text)
    text = text.replace("\u200b", "").replace("{{כ}}", "")
    text = re.sub(r"\b((?:col|row)span)=”(\d+)”", r'\1="\2"', text)
    text = re.sub(r"\{\{\s*width=\"[^\"]*\"\s*\|\s*", "{{", text)
    text = re.sub(r"\b((?:col|row)span)=(\d+)\"", r'\1="\2"', text)
    return re.sub(r"(\|\||!!)\s*!\s*(?=(?:col|row)span=)", r"\1 ", text)


def split_page(content: str) -> Sections:
    # A comment can stand around a link inside a sentence: the blank before it stays when a word follows.
    text = re.sub(r"([ \t]*)<!(?:--)?.*?-->(?=([א-ת\w])?)", lambda m: " " if m[1] and m[2] else "", content.replace("\r", ""), flags=re.S)
    text = _tidy(text)
    text = re.sub(r"<ויקי>.*?</ויקי>", "", text, flags=re.S)
    text = re.sub(r"[ \t]*__(?:TOC|NOTOC|NOSUB)__", "", text)
    text = re.sub(r"^\{\{חוקי [^{}]*\}\}\s*$", "", text, flags=re.M)  # navigation box
    text = re.sub(r"<math[^>]*>(.*?)</math>", lambda m: _formula(m[1]), text, flags=re.S)
    text = re.sub(r"<span dir=\"?ltr\"?>(.*?)</span>", "\u2066\\1\u2069", text)  # keeps 3×10 W/cm in order
    text = re.sub(r"</?(?:div|span|u|i|b)\b[^>]*>|<nowiki */>|\|\s*(?:כיוון=rtl|גודל=\d+%)\s*(?=\|)", "", text)
    text = re.sub(r"[ \t]*\[---\][ \t]*", " ", text)  # dot leaders
    text = re.sub(r"^\[\[קטגוריה:[^\]]*\]\]\s*$", "", text, flags=re.M)

    title = re.search(r"^<שם>[ \t]*\n?(.+)$", text, re.M)
    ident = re.search(r"^<מאגר (\d+)(?: תיקון (\d+))?[^>]*>$", text, re.M)  # laws only
    if not title:
        raise Unsupported("missing <שם>")
    source = re.search(r"^<מקור>", text, re.M)
    if not source:
        raise Unsupported("missing <מקור>")
    rest = text[source.end():]
    start = re.search(r"^(?:@|=|:|\{\||__|<(?:מבוא|הקדמה)>)", rest, re.M)
    if not start:
        raise Unsupported("no body")
    history, rest = rest[:start.start()], rest[start.start():]

    adopted = signatures = None
    if m := re.search(r"^<חתימ(?:ות|ה) *>(.*)\Z", rest, re.M | re.S):
        # A glossary may follow the signatures; it belongs to the body.
        signatures, *after = re.split(r"^(?==)", m.group(1).replace("<פרסום>", ""), maxsplit=1, flags=re.M)
        rest = rest[:m.start()] + "\n".join(after)
    if m := re.search(r"^<פרסום>[ \t]*\n?(.*)$", rest, re.M):
        adopted, rest = m.group(1).strip(), rest[:m.start()] + rest[m.end():]
        if m := re.search(r"^<פרסום>(.*)$", rest, re.M):  # the signature, under the wrong mark
            signatures, rest = f"{m[1]}\n{signatures or ''}", rest[:m.start()] + rest[m.end():]
    preamble = ""
    if m := re.match(r"<(?:מבוא|הקדמה)>(.*?)(?=^(?:@|=)|\Z)", rest, re.M | re.S):
        preamble, rest = m.group(1), rest[m.end():]
    law_id, amendment = ident.groups() if ident else ("", None)
    return Sections(title.group(1).strip(), law_id, amendment, history, preamble,
                    rest, adopted, signatures or "")


def parse_page(page: RawPage, page_url: str) -> Law:
    s = split_page(page.content)
    signatures = []
    for line in s.signatures.split("\n"):
        line = line.strip()
        if line:
            signatures.append(flatten(parse_inline(line.lstrip("* "))).replace(" | ", ", "))
    law = Law(
        id=s.law_id, jurisdiction="il", language="he", text_version="consolidated",
        title=flatten(parse_inline(_take_fix(s.title)[0])),
        source=Source(
            name="ספר החוקים הפתוח, ויקיטקסט", url=page_url, revision=page.revision,
            revised_at=page.timestamp, licence="CC BY-SA 4.0",
            licence_url="https://creativecommons.org/licenses/by-sa/4.0/deed.he",
            last_amendment_id=s.last_amendment),
        preamble=parse_blocks(s.preamble), body=parse_blocks(s.body),
        adopted=flatten(parse_inline(s.adopted)) if s.adopted else None,
        signatures=signatures, history=parse_history(s.history),
    )
    assign_anchors(law.body)
    return law
