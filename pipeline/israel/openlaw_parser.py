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
from dataclasses import dataclass
from urllib.parse import quote

from common.law_model import Amendment, Law, Node, Run, Source, flatten, walk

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


# ─── Inline text ─────────────────────────────────────────────────────────────

_ANCHOR_TAG = re.compile(r"\s*<עוגן:?[^>]*>")
# Text that no markup can start in; whitespace before an anchor tag belongs to the tag.
_PLAIN = re.compile(r"(?:[^(\[{<'\s]|\s(?!\s*<עוגן))+")
_TRANSPARENT_TEMPLATES = {"מוקטן", "ממורכז"}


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
            _append_text(runs, m.group(0))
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
            end = s.find("]]", i)
            if end < 0:
                raise Unsupported(f"unclosed link: {s[i:i + 60]}")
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
            depth, j = 0, i
            while j < len(s):
                if s[j:j + 2] == "{{":
                    depth, j = depth + 1, j + 2
                elif s[j:j + 2] == "}}":
                    depth, j = depth - 1, j + 2
                    if not depth:
                        break
                else:
                    j += 1
            if depth:
                raise Unsupported(f"unclosed template: {s[i:i + 60]}")
            name, *args = _split_pipes(s[i + 2:j - 2])
            if name == "ריק":
                pass
            elif name == "ש" and not args:
                _append_text(runs, "\n")
            elif name in _TRANSPARENT_TEMPLATES and len(args) == 1:
                _extend(runs, parse_inline(args[0]))
            else:
                raise Unsupported(f"template: {name}")
            i = j
        elif s.startswith("<s>", i):
            end = s.find("</s>", i)
            if end < 0:
                raise Unsupported("strike-through spanning several lines")
            runs.append(Run(kind="struck", runs=parse_inline(s[i + 3:end])))
            i = end + 4
        elif m := _ANCHOR_TAG.match(s, i):
            i = m.end()
        elif m := re.compile(r"<br ?/?>").match(s, i):
            _append_text(runs, "\n")
            i = m.end()
        elif m := re.compile(r"</?[^\W\d]").match(s, i):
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
_SPAN = re.compile(r"\b(col|row)span=\"?(\d+)\"?")


def _take_fix(s: str) -> tuple[str, str | None]:
    fixes = [f.strip() for f in _FIX.findall(s)]
    return _FIX.sub("", s).strip(), ", ".join(fixes) or None


def _parse_table(lines: list[str]) -> Node:
    node = Node("table")
    row: list[str] | None = None
    raw: list[tuple[bool, list[str]]] = []
    for line in lines:
        s = line.strip()
        if s.startswith("|-"):
            row = None
        elif s[:1] in "|!" and s:
            header = s[0] == "!"
            if row is None:
                row = []
                raw.append((header, row))
            row.extend(re.split(r"!!|\|\|", s[1:]) if header else s[1:].split("||"))
        elif s and row:
            row[-1] += "{{ש}}" + s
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
        node.rows.append([parse_inline(re.sub(r"^\s*:+\s*", "", _CELL_ATTRS.sub("", c)).strip()) for c in cells])
        if header and node.header_rows == len(node.rows) - 1:
            node.header_rows += 1
    if node.spans:
        _check_grid(node)
    return node


def _check_grid(node: Node) -> None:
    """Merged cells must still tile a rectangle, or values would shift to a wrong column."""
    spans = {(r, c): (cols, rows) for r, c, cols, rows in node.spans}
    widths = [0] * len(node.rows)
    for r, row in enumerate(node.rows):
        for c in range(len(row)):
            cols, rows = spans.get((r, c), (1, 1))
            if r + rows > len(node.rows):
                raise Unsupported("merged cell runs past the end of its table")
            for k in range(r, r + rows):
                widths[k] += cols
    if len(set(widths)) != 1:
        raise Unsupported(f"merged cells leave uneven rows: {widths}")


_COLUMNS_ROW = re.compile(r"(?:@\s*)?(?P<fix>\((?:תיקון|תקון|תיקונים):.*?\)\s*)?:\s*\{\{טורים שווים(?P<head> ממורכז)?\s*\|")


def _columns_row(text: str) -> tuple[bool, list[list[Run]]]:
    """One row of the two-column layout templates. An amendment citation stays with its row."""
    m = _COLUMNS_ROW.match(text)
    if not text.endswith("}}"):
        raise Unsupported(f"text after columns: {text[-50:]}")
    cells = [parse_inline(re.sub(r"\s*\n:*\s*", "\n", c).strip()) for c in _split_pipes(text[m.end():-2])]
    if m["fix"]:
        cells[0].append(Run(kind="note", runs=[Run(" " + m["fix"].strip())]))
    return bool(m["head"]), cells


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
        self.stack.append((depth, node))

    def attach(self, node: Node) -> None:
        """An unindented table belongs to the provision above it and does not end it."""
        while self.stack and self.stack[-1][1].kind == "table":
            self.stack.pop()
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
    # {{עמודות|3|a {{ש}} b}} only lays a list out in columns: one provision per item.
    text = re.sub(r"^(:+)[ \t]*\{\{עמודות\|\d+\|(.*)\}\}[ \t]*$",
                  lambda m: "\n".join(f"{m[1]} {item.strip()}" for item in m[2].split("{{ש}}")),
                  text, flags=re.M)
    lines = text.split("\n")
    columns: Node | None = None
    i = 0
    while i < len(lines):
        line = lines[i].strip()
        i += 1
        if not line or re.fullmatch(r"-{3,}|—", line):
            continue
        if _COLUMNS_ROW.match(line):
            while line.count("{{") > line.count("}}") and i < len(lines):
                line += "\n" + lines[i].strip()
                i += 1
            header, cells = _columns_row(line)
            if columns is None:
                columns = Node("table", header_rows=int(header))
                b.attach(columns)
            elif header:
                raise Unsupported("second header in a columns table")
            columns.rows.append(cells)
            if len(cells) != len(columns.rows[0]):
                raise Unsupported(f"columns row with {len(cells)} cells: {line[:60]}")
            continue
        columns = None
        if m := re.match(r"(:*)\s*\{\|", line):
            start = i
            while i < len(lines) and not lines[i].strip().startswith("|}"):
                i += 1
            if i == len(lines):
                raise Unsupported("unclosed table")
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
        elif line[0] in "|!*#;<{":
            raise Unsupported(f"line: {line[:60]}")
        else:
            b.child(1, Node("paragraph", runs=parse_inline(line)))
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


def title_key(title: str) -> str:
    """Compare law titles regardless of year, dashes, quotes and '[נוסח משולב]'."""
    t = re.sub(r"[־–—‒―]", "-", title)
    t = re.sub(r"\[(?:נוסח|פקודה)[^\]]*\]", "", t)
    t = re.sub(r",?\s*\(?ה?תש[^\s,]*?\s*-\s*\d{4}\)?|,\s*(?:מס'\s*\d+\s*לשנת\s*)?\d{4}", "", t)
    t = re.sub(r"[\"'׳״”“„’‘]", "", t)
    return re.sub(r"\s+", " ", t).strip(" ,.")


_SECTION_REF = re.compile(rf"^(?:[ובלמכשה]*)סעי(?:ף|פים|פי)\s+(\d+[{HE}]*\d*[{HE}]*)(?:\([^()]*\))*(?=\s|$)")
_LAW_REF = re.compile(r"(?:^|\s)[ובלמכשה]*?((?:חוק|פקודת|תקנות|צו|תקנון|כללי|נוהל)(?:[\s:־-].*)?)$")


def link_target(raw: str, label: str) -> tuple[str | None, str | None]:
    """(law title or None for 'this law', section number or None); (None, None) = unknown."""
    ref = raw
    if raw in ("", "+") or raw.startswith("=") or raw.endswith("="):
        ref = "" if raw == "+" else label
    section = _SECTION_REF.match(ref)
    law = _LAW_REF.search(ref)
    if law and re.fullmatch(r"(?:חוק|חוק[־-]יסוד|פקודה)(?: זה| זו)?", law.group(1).strip()):
        return None, section.group(1) if section and law.group(1).endswith("זה") else None
    if law:
        return law.group(1).strip(), section.group(1) if section else None
    if section and section.end() == len(ref):
        return None, section.group(1)
    return None, None


def reshumot_url(ref: str) -> str | None:
    ref = ref.strip()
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


def resolve_links(law: Law, law_ids: dict[str, str], pages: dict[str, str],
                  full_titles: dict[str, str] | None = None) -> None:
    """Turn raw targets into law/section/url. Anything uncertain becomes plain text.

    law_ids: title_key -> id of a law in our corpus; pages: title_key -> external URL;
    full_titles: id -> title with its year.
    """
    own = title_key(law.title)
    anchors = {n.anchor for n in walk(law.body) if n.anchor}
    prefix = ""
    nodes = law.preamble + law.body
    for position, node in enumerate(nodes):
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
                title, section = link_target(raw, flatten(run.runs))
                key = title_key(title) if title else own
                known = law.title if key == own else (full_titles or {}).get(law_ids.get(key, ""))
                if title and _other_law(title, known):
                    pass
                elif title and key != own:
                    if key in law_ids:
                        run.law = law_ids[key]
                        run.section = f"section-{section}" if section else None
                    else:
                        run.url = pages.get(key)
                elif section and f"section-{section}" in anchors \
                        and not (prefix and f"{prefix}section-{section}" in anchors):
                    run.section = f"section-{section}"
                if not (run.url or run.law or run.section):
                    run.kind = "text"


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
    volume = ""
    i = 0
    while (i := text.find("((", i)) >= 0:
        end = _remark_end(text, i)
        if end is None:
            raise Unsupported(f"history entry: {text[i:i + 60]}")
        citation, *rest = [p.strip() for p in _split_pipes(text[i + 2:end - 2])]
        if m := re.match(r"[^,]*תש[^,\s]*", citation):
            volume = m.group(0)
        elif volume:
            citation = f"{volume}, {citation}"
        title = flatten(parse_inline(rest[0])) if rest else None
        out.append(Amendment(citation, title, reshumot_url(rest[1]) if len(rest) > 1 else None))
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


def split_page(content: str) -> Sections:
    text = re.sub(r"[ \t]*<!--.*?-->", "", content.replace("\r", ""), flags=re.S)
    text = re.sub(r"<ויקי>.*?</ויקי>", "", text, flags=re.S)
    text = re.sub(r"[ \t]*__(?:TOC|NOTOC|NOSUB)__", "", text)
    text = re.sub(r"^\[\[קטגוריה:[^\]]*\]\]\s*$", "", text, flags=re.M)

    title = re.search(r"^<שם>[ \t]*\n?(.+)$", text, re.M)
    ident = re.search(r"^<מאגר (\d+)(?: תיקון (\d+))?[^>]*>$", text, re.M)
    if not title or not ident:
        raise Unsupported("missing <שם> or <מאגר>")
    source = re.search(r"^<מקור>", text, re.M)
    if not source:
        raise Unsupported("missing <מקור>")
    rest = text[source.end():]
    start = re.search(r"^(?:@|=|:|\{\||__|<(?:מבוא|הקדמה)>)", rest, re.M)
    if not start:
        raise Unsupported("no body")
    history, rest = rest[:start.start()], rest[start.start():]

    adopted = signatures = None
    if m := re.search(r"^<חתימ(?:ות|ה)>(.*)\Z", rest, re.M | re.S):
        signatures, rest = m.group(1), rest[:m.start()]
    if m := re.search(r"^<פרסום>[ \t]*\n?(.*)$", rest, re.M):
        adopted, rest = m.group(1).strip(), rest[:m.start()] + rest[m.end():]
    preamble = ""
    if m := re.match(r"<(?:מבוא|הקדמה)>(.*?)(?=^(?:@|=)|\Z)", rest, re.M | re.S):
        preamble, rest = m.group(1), rest[m.end():]
    return Sections(title.group(1).strip(), ident.group(1), ident.group(2), history, preamble,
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
