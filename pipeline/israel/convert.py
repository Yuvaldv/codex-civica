#!/usr/bin/env python3
"""Open Law Book -> data/laws/israel/<id>.json -> laws/israel/<id>.md

  python pipeline/israel/convert.py --law-id 2000037 --law-id 2000045
  python pipeline/israel/convert.py --all --dry-run     # test every law, write nothing
  python pipeline/israel/convert.py --law-id 2000037 --offline   # re-render from cache

Deterministic: the same cached inputs always give the same files. A law that fails
to parse or validate is reported and its existing page is left untouched.
"""
from __future__ import annotations

import argparse
import json
import logging
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from pathlib import Path

PIPELINE_DIR = Path(__file__).resolve().parent.parent
if str(PIPELINE_DIR) not in sys.path:
    sys.path.insert(0, str(PIPELINE_DIR))

from common.frontmatter import quote, render_frontmatter, split_frontmatter  # noqa: E402
from common.law_markdown import render_body  # noqa: E402
from common.law_model import Law, Run, to_json, walk  # noqa: E402
from israel import knesset, wikisource  # noqa: E402
from israel.openlaw_parser import (  # noqa: E402
    RawPage, Unsupported, parse_page, referenced_titles, resolve_links, title_key)
from israel.validate import validate  # noqa: E402

ROOT = PIPELINE_DIR.parent
PAGES_DIR = ROOT / "laws" / "israel"
JSON_DIR = ROOT / "data" / "laws" / "israel"
CACHE_DIR = ROOT / "data" / "raw" / "israel" / "openlaw"

LABELS = {"amended": "תיקונים", "signatures": "חתומים", "history": "פרסומים ותיקונים"}

# Frontmatter that comes from the Knesset register and is still true of the new text.
KEEP = ("law_id", "title_he", "title", "sidebar_label", "hide_table_of_contents", "publication_date",
        "latest_publication_date", "is_basic_law", "law_validity", "category", "law_tags", "ministry_ids",
        "source_pdf")  # the PDF of the original enactment


def existing_frontmatter(law_id: str) -> str:
    return split_frontmatter((PAGES_DIR / f"{law_id}.md").read_text(encoding="utf-8"))[0]


def field(fm: str, name: str) -> str:
    m = re.search(rf"^{name}:\s*(.*)$", fm, re.M)
    value = m.group(1).strip() if m else ""
    return json.loads(value) if value.startswith('"') else value


def kept_lines(fm: str) -> list[str]:
    out, keep = [], False
    for line in fm.strip().strip("-").strip("\n").split("\n"):
        if not line.startswith((" ", "\t")):
            keep = line.split(":", 1)[0] in KEEP
        if keep:
            out.append(line)
    return out


def frontmatter(law: Law, fm: str) -> str:
    title, year = field(fm, "title_he"), field(fm, "publication_date")[:4]
    lines = kept_lines(fm)
    lines += [
        "description: " + quote(f"{title}{f' ({year})' if year else ''} — נוסח משולב הכולל תיקונים, "
                                "מסעיף לסעיף עם קישורים פנימיים, לקריאה חינם ב-Codex Civica."),
        "text_version: consolidated",
        f"source_name: {quote(law.source.name)}",
        f"source_url: {quote(law.source.url)}",
        f"source_revision: {quote(law.source.revision)}",
        f"source_revised_at: {quote(law.source.revised_at)}",
        f"source_licence: {quote(law.source.licence)}",
        "generated_by: pipeline/israel/convert.py",
    ]
    if law.pending:
        lines.append("pending_amendments:")
        lines += [f"  - {quote(f'{a.title} ({a.citation})')}" for a in law.pending]
    return render_frontmatter(lines)


def load_raw(ids: dict[str, str], offline: bool) -> dict[str, dict]:
    """Source page + register for each law, cached under data/raw (not committed)."""
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    if not offline:
        pages = wikisource.fetch_sources(ids)
        with ThreadPoolExecutor(4) as pool:  # stay gentle with the Knesset server
            registers = dict(zip(pages, pool.map(knesset.register, pages)))
        for law_id, page in pages.items():
            (CACHE_DIR / f"{law_id}.json").write_text(json.dumps(
                {"page": asdict(page), "register": registers[law_id]}, ensure_ascii=False), encoding="utf-8")
    return {i: json.loads(p.read_text(encoding="utf-8"))
            for i in ids if (p := CACHE_DIR / f"{i}.json").exists()}


def search_title(title: str) -> str:
    """'חוק X [נוסח משולב], התשכ"ט-1969' -> page name 'חוק X'."""
    t = re.sub(r"\s*\[[^\]]*\]", "", title)
    t = re.sub(r",\s*(?:ה?תש|\d{4}|מס['׳]).*$", "", t)
    return re.sub(r"[־–—]", "-", t).strip(" ,.")


def load_pages(laws: list[Law], corpus: dict[str, str], offline: bool) -> dict[str, str]:
    """title_key -> URL of referenced laws outside our corpus that really exist."""
    cache = CACHE_DIR / "_pages.json"
    known: dict[str, str | None] = json.loads(cache.read_text(encoding="utf-8")) if cache.exists() else {}
    wanted = {search_title(t) for law in laws for t in referenced_titles(law) if title_key(t) not in corpus}
    wanted = {t for t in wanted if t and len(t.encode()) < 250 and not re.search(r"[|\[\]{}<>#\n]", t)}
    if new := (wanted - known.keys() if not offline else set()):
        live = wikisource.existing_pages(new)
        known.update({t: live.get(t) for t in new})
        cache.write_text(json.dumps(known, ensure_ascii=False, indent=0, sort_keys=True), encoding="utf-8")
    return {title_key(t): url for t, url in known.items() if url}


def anchors_on(law_id: str) -> set[str]:
    page = PAGES_DIR / f"{law_id}.md"
    return set(re.findall(r'<span id="([^"]+)"', page.read_text(encoding="utf-8"))) if page.exists() else set()


def linker(anchors: dict[str, set[str]]):
    """Link renderer. A section missing from the target page degrades to a page link."""
    def link(run: Run) -> str | None:
        if run.url:
            return run.url
        if not run.law:
            return f"#{run.section}" if run.section else None
        if run.law not in anchors:
            anchors[run.law] = anchors_on(run.law)
        return f"./{run.law}.md" + (f"#{run.section}" if run.section in anchors[run.law] else "")
    return link


def convert(ids: list[str], *, offline: bool = False, dry_run: bool = False) -> int:
    corpus = {title_key(field(existing_frontmatter(p.stem), "title_he")): p.stem
              for p in PAGES_DIR.glob("[0-9]*.md")}
    titles = {i: field(existing_frontmatter(i), "title_he") for i in ids}
    raw = load_raw(titles, offline)
    failures: dict[str, list[str]] = {i: ["no source page found"] for i in ids if i not in raw}

    laws: dict[str, Law] = {}
    for law_id, data in raw.items():
        page = RawPage(**data["page"])
        try:
            laws[law_id] = parse_page(page, wikisource.page_url(page.title))
            laws[law_id].pending = knesset.pending_amendments(data["register"], laws[law_id].history)
        except Unsupported as e:
            failures[law_id] = [f"unsupported: {e}"]
    pages = load_pages(list(laws.values()), corpus, offline)
    for law in laws.values():
        resolve_links(law, corpus, pages)

    # Anchors as they will be after this run: new laws from the parse, others from disk.
    link = linker({i: {n.anchor for n in walk(law.body) if n.anchor} for i, law in laws.items()})

    for law_id, law in sorted(laws.items()):
        body = render_body(law, LABELS, link)
        if errors := validate(law, raw[law_id]["page"]["content"], body, law_id):
            failures[law_id] = errors
            continue
        sections = sum(n.kind == "section" for n in law.body)
        print(f"ok    {law_id}  {sections:>3} sections  {len(law.history):>3} publications  "
              f"{len(law.pending)} pending  {titles[law_id]}")
        if not dry_run:
            JSON_DIR.mkdir(parents=True, exist_ok=True)
            (JSON_DIR / f"{law_id}.json").write_text(to_json(law), encoding="utf-8")
            (PAGES_DIR / f"{law_id}.md").write_text(
                frontmatter(law, existing_frontmatter(law_id)) + body, encoding="utf-8")

    for law_id, errors in sorted(failures.items()):
        print(f"FAIL  {law_id}  {titles[law_id]}", *errors, sep="\n        ")
    print(f"{len(ids) - len(failures)} converted, {len(failures)} failed")
    return 1 if failures else 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    which = parser.add_mutually_exclusive_group(required=True)
    which.add_argument("--law-id", action="append", help="repeatable")
    which.add_argument("--all", action="store_true", help="every law already on the site")
    parser.add_argument("--offline", action="store_true", help="use cached downloads only")
    parser.add_argument("--dry-run", action="store_true", help="parse and validate, write no laws")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    ids = args.law_id or sorted(p.stem for p in PAGES_DIR.glob("[0-9]*.md"))
    return convert(ids, offline=args.offline, dry_run=args.dry_run)


if __name__ == "__main__":
    raise SystemExit(main())
