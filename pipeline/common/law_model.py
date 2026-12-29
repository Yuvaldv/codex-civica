"""Country-blind structured form of one law: the canonical record.

Every country adapter produces a `Law`; Markdown (common/law_markdown.py) and any
later export are derived from its JSON. Stdlib only, no country knowledge.
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

SCHEMA_VERSION = 1

RUN_KINDS = {"text", "link", "note", "struck", "sub", "sup", "b", "i", "u", "table", "image"}
NODE_KINDS = {"heading", "section", "paragraph", "definition", "table"}


@dataclass
class Run:
    """A stretch of inline text. `note` is editorial, i.e. not the legislator's words;
    `struck` is text the source marks as no longer operative; `table` is a table inside
    a table cell; `image` is a picture at `url`, and its text says what the picture is."""

    text: str = ""
    kind: str = "text"
    law: str | None = None      # link target: another law's id (None = this law)
    section: str | None = None  # link target: section number
    url: str | None = None      # link target: external
    runs: list["Run"] = field(default_factory=list)  # children of note/struck
    table: "Node | None" = None  # kind "table" only


@dataclass
class Node:
    kind: str
    number: str | None = None
    title: list[Run] = field(default_factory=list)
    runs: list[Run] = field(default_factory=list)
    amended_by: str | None = None  # verbatim citation of the amending publications
    level: int = 0                 # headings only: nesting level, 1 = outermost
    anchor: str | None = None
    rows: list[list[list[Run]]] = field(default_factory=list)  # tables only
    header_rows: int = 0
    # Merged cells only: [row, index in that row, colspan, rowspan]
    spans: list[list[int]] = field(default_factory=list)
    children: list["Node"] = field(default_factory=list)


@dataclass
class Amendment:
    citation: str
    title: str | None = None
    url: str | None = None
    struck: bool = False  # the source marks it as no longer in effect


@dataclass
class Source:
    name: str
    url: str
    revision: str
    revised_at: str
    licence: str
    licence_url: str
    last_amendment_id: str | None = None  # newest amendment the text says it includes


@dataclass
class Law:
    id: str
    jurisdiction: str
    language: str
    title: str
    text_version: str  # "consolidated" | "as_enacted"
    source: Source
    preamble: list[Node] = field(default_factory=list)
    body: list[Node] = field(default_factory=list)
    adopted: str | None = None
    signatures: list[str] = field(default_factory=list)
    history: list[Amendment] = field(default_factory=list)
    # Amendments an official register lists but the source text does not mention.
    pending: list[Amendment] = field(default_factory=list)
    schema_version: int = SCHEMA_VERSION


def walk(nodes: list[Node]):
    for node in nodes:
        yield node
        yield from walk(node.children)


def flatten(runs: list[Run]) -> str:
    return "".join(r.text + flatten(r.runs) + _flatten_table(r.table) for r in runs)


def _flatten_table(table: Node | None) -> str:
    return "".join("\n" + " ".join(flatten(c) for c in row) for row in table.rows) + "\n" if table else ""


def _prune(value):
    """Drop empty optional fields so the JSON (and its git diff) stays readable."""
    if isinstance(value, dict):
        out = {k: _prune(v) for k, v in value.items()}
        return {k: v for k, v in out.items() if v not in (None, [], "", 0) and (k, v) != ("kind", "text")}
    if isinstance(value, list):
        return [_prune(v) for v in value]
    return value


def to_json(law: Law) -> str:
    return json.dumps(_prune(asdict(law)), ensure_ascii=False, indent=1) + "\n"


def _run(d: dict) -> Run:
    table = _node(d["table"]) if "table" in d else None
    return Run(**{**d, "runs": [_run(r) for r in d.get("runs", [])], "table": table})


def _node(d: dict) -> Node:
    return Node(**{
        **d,
        "title": [_run(r) for r in d.get("title", [])],
        "runs": [_run(r) for r in d.get("runs", [])],
        "rows": [[[_run(r) for r in cell] for cell in row] for row in d.get("rows", [])],
        "children": [_node(c) for c in d.get("children", [])],
    })


def from_json(text: str) -> Law:
    d = json.loads(text)
    return Law(**{
        **d,
        "source": Source(**d["source"]),
        "preamble": [_node(n) for n in d.get("preamble", [])],
        "body": [_node(n) for n in d.get("body", [])],
        "history": [Amendment(**a) for a in d.get("history", [])],
        "pending": [Amendment(**a) for a in d.get("pending", [])],
    })


def load(path: Path) -> Law:
    return from_json(path.read_text(encoding="utf-8"))
