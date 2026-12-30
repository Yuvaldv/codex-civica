#!/usr/bin/env python3
"""Open Law Book -> data/laws/israel/<id>.json -> laws/israel/<id>.md

  python pipeline/israel/convert.py --law-id 2000037 --law-id 2000045
  python pipeline/israel/convert.py --all --dry-run     # test every law, write nothing
  python pipeline/israel/convert.py --law-id 2000003    # a law not on the site yet: adds it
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
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from datetime import date
from functools import cache
from pathlib import Path

PIPELINE_DIR = Path(__file__).resolve().parent.parent
if str(PIPELINE_DIR) not in sys.path:
    sys.path.insert(0, str(PIPELINE_DIR))

from common.frontmatter import quote, render_frontmatter, split_frontmatter  # noqa: E402
from common.law_markdown import render_body  # noqa: E402
from common.law_model import Law, Run, to_json, walk  # noqa: E402
from israel import knesset, parts, remarks, wikisource  # noqa: E402
from israel.openlaw_parser import (  # noqa: E402
    RawPage, Unsupported, nearest_anchor, parse_page, referenced_titles, resolve_links, spell_out_references, title_key)
from israel.validate import validate  # noqa: E402

ROOT = PIPELINE_DIR.parent
PAGES_DIR = ROOT / "laws" / "israel"
JSON_DIR = ROOT / "data" / "laws" / "israel"
CACHE_DIR = ROOT / "data" / "raw" / "israel" / "openlaw"
CORRECTIONS = ROOT / "data" / "corrections" / "israel.json"

LABELS = {"amended": "תיקונים", "signatures": "חתומים", "history": "מקורות רשמיים: הפרסום המקורי והתיקונים"}

# Frontmatter that comes from the Knesset register and is still true of the new text.
KEEP = ("law_id", "title_he", "title", "sidebar_label", "hide_table_of_contents", "publication_date",
        "latest_publication_date", "is_basic_law", "is_budget_law", "law_validity", "category", "law_tags", "ministry_ids",
        "source_pdf")  # the PDF of the original enactment


def existing_frontmatter(law_id: str) -> str:
    if not (PAGES_DIR / f"{law_id}.md").exists():
        return new_frontmatter(law_id)
    return split_frontmatter((PAGES_DIR / f"{law_id}.md").read_text(encoding="utf-8"))[0]


@cache
def in_force() -> dict[str, dict]:
    """The Knesset register of laws in force or yet to start, cached under data/raw (not committed)."""
    path = CACHE_DIR / "_laws.json"
    if not path.exists():
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(knesset.laws_in_force(), ensure_ascii=False), encoding="utf-8")
    return json.loads(path.read_text(encoding="utf-8"))


def without_year(name: str) -> str:
    return re.sub(r',?\s*ה?תש[א-ת]*["״][א-ת]\s*[-–]\s*\d{4}$', "", name).strip()


@cache
def repeated_names() -> set[str]:
    """Names that differ only by year, as with annual budget laws; these keep the year."""
    return {n for n, k in Counter(without_year(e["name"]) for e in in_force().values()).items() if k > 1}


def new_frontmatter(law_id: str) -> str:
    """Metadata of a law that has no page yet, from the Knesset register."""
    if law_id not in in_force():
        raise SystemExit(f"{law_id} is not in force in the Knesset register, now or later")
    e = in_force()[law_id]
    title = without_year(e["name"])
    title = quote(e["name"] if title in repeated_names() else title)
    lines = [f"law_id: {law_id}", f"title_he: {title}", f"title: {title}", f"sidebar_label: {title}",
             "hide_table_of_contents: true", f"publication_date: {e['published'] or '~'}"]
    if e["latest"] and e["latest"] != e["published"]:
        lines.append(f"latest_publication_date: {e['latest']}")
    lines += ["is_basic_law: true"] * e["basic"] + ["is_budget_law: true"] * e["budget"]
    lines.append(f"law_validity: {quote(e['validity'])}")
    if e["category"]:
        lines.append(f"category: {e['category']}")
    if e["tags"]:
        lines += ["law_tags:", *(f"  - {quote(t)}" for t in e["tags"])]
    if e["ministries"]:
        lines.append(f"ministry_ids: {json.dumps(e['ministries'])}")
    return render_frontmatter(lines)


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
    entry = in_force().get(law.id, {})
    if entry.get("starts", "") > date.today().isoformat():
        lines.append(f"in_force_from: {entry['starts']}")
        if entry["starts_note"]:  # some of its sections start on another day
            lines.append("in_force_partly: true")
    if entry.get("ended"):
        last_day, note = entry["ended"]
        lines.append(f"expired_on: {last_day}")
        if note:
            lines.append(f"expired_note: {quote(note)}")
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


def page_body(law: Law, link) -> str:
    """As it is checked, but without the editor's remarks on the wording: the page has the comparison with the
    official files (crosscheck.py), and one list of differences is enough. The JSON keeps the remarks."""
    body = render_body(law, LABELS, link, nest_history=True, aside=remarks.is_remark)
    if f"\n## {LABELS['history']}\n" not in body:
        return body
    # An omitted form is in the booklet of the law or of an amendment: all of them are listed at the foot of the page.
    foot = re.sub(r"[^\w ]", "", LABELS["history"]).replace(" ", "-")
    return re.sub(r"(?m)^(.*\(הטופס הושמט\)\.?)(?=</small>$)", rf"\1 [לפרסומים המקוריים בתחתית הדף](#{foot})", body)


def corrected(law_id: str, content: str, corrections: Path = CORRECTIONS) -> str:
    """Slips of the source that a person has checked against the official file (`data/corrections/israel.json`).
    When the source has mended one itself, its line no longer applies and is left alone."""
    known = json.loads(corrections.read_text(encoding="utf-8")) if corrections.exists() else {}
    for c in known.get(law_id, []):
        if content.count(c["find"]) == 1:
            content = content.replace(c["find"], c["replace"])
    return content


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


def load_pages(laws: list[Law], corpus: dict[str, str], offline: bool) -> dict[str, str]:
    """title_key -> URL of referenced laws outside our corpus that really exist."""
    cache = CACHE_DIR / "_pages.json"
    known: dict[str, str | None] = json.loads(cache.read_text(encoding="utf-8")) if cache.exists() else {}
    wanted = {wikisource.search_title(t) for law in laws for t in referenced_titles(law) if title_key(t) not in corpus}
    wanted = {t for t in wanted if t and len(t.encode()) < 250 and not re.search(r"[|\[\]{}<>#\n]", t)}
    if new := (wanted - known.keys() if not offline else set()):
        for chunk in wikisource._chunks(sorted(new), 500):  # saved as it goes: the server may stop us
            live = wikisource.existing_pages(set(chunk))
            known.update({t: live.get(t) for t in chunk})
            cache.write_text(json.dumps(known, ensure_ascii=False, indent=0, sort_keys=True), encoding="utf-8")
    return {title_key(t): url for t, url in known.items() if url}


def anchors_on(law_id: str) -> set[str]:
    page = PAGES_DIR / f"{law_id}.md"
    return set(re.findall(r'<span id="([^"]+)"', page.read_text(encoding="utf-8"))) if page.exists() else set()


@cache
def headings_on(page: Path) -> list[parts.Heading]:
    """The headings of a law or regulation that is already on the site."""
    text = page.read_text(encoding="utf-8") if page.exists() else ""
    return parts.headings([(len(m[1]), re.sub(r"<[^>]*>|\]\([^)]*\)|[\\\[]", "", m[2]), m[3])
                           for m in re.finditer(r'^(#+) (.*?) ?<span id="(part-\d+)"', text, re.M)])


@cache
def on_this_site() -> dict[str, str]:
    """Address of a source page -> its page here: laws and regulations. Not where the text is missing here."""
    pages = {f"{folder}/{p.stem}": split_frontmatter(p.read_text(encoding="utf-8"))[0]
             for folder in ("laws/israel", "regulations/israel") for p in (ROOT / folder).glob("[0-9]*.md")}
    return {field(fm, "source_url"): page for page, fm in pages.items() if not field(fm, "missing_text")}


@cache
def page_on_site(url: str) -> tuple[str, list[parts.Heading]] | None:
    """Title with its year, and headings, of the page here that has the text of this address."""
    if not (here := on_this_site().get(url)):
        return None
    page = ROOT / f"{here}.md"
    title = re.search(r"^# (.*)", page.read_text(encoding="utf-8"), re.M)
    return title[1].replace("\\", "") if title else "", headings_on(page)


def linker(anchors: dict[str, set[str]]):
    """Link renderer. A section missing from the target page degrades to a page link."""
    def link(run: Run) -> str | None:
        if run.url:
            if not (here := on_this_site().get(run.url)):
                return run.url
            if here not in anchors:
                anchors[here] = set(re.findall(r'<span id="([^"]+)"', (ROOT / f"{here}.md").read_text(encoding="utf-8")))
            section = nearest_anchor(run.section, anchors[here])
            return f"../../{here}.md" + (f"#{section}" if section else "")
        if not run.law:
            return f"#{run.section}" if run.section else None
        if run.law not in anchors:
            anchors[run.law] = anchors_on(run.law)
        section = nearest_anchor(run.section, anchors[run.law])
        return f"./{run.law}.md" + (f"#{section}" if section else "")
    return link


def corpus_of(titles: dict[str, str]) -> dict[str, str]:
    """title_key -> law id. A key shared by two laws is left out: a wrong link is worse than none."""
    keys = Counter(title_key(t) for t in titles.values())
    return {title_key(t): i for i, t in titles.items() if keys[title_key(t)] == 1}


def published_titles() -> dict[str, str]:
    """law id -> title with its year, for the laws a partial run does not read."""
    titles = {}
    for path in JSON_DIR.glob("*.json"):
        with path.open(encoding="utf-8") as f:
            line = next(x for x in f if x.startswith(' "title": '))
        titles[path.stem] = json.loads(line.split(": ", 1)[1].rstrip().rstrip(","))
    return titles


def convert(ids: list[str], *, offline: bool = False, dry_run: bool = False) -> int:
    titles = {i: field(existing_frontmatter(i), "title_he") for i in ids}
    on_site = {p.stem: field(existing_frontmatter(p.stem), "title_he") for p in PAGES_DIR.glob("[0-9]*.md")}
    full_titles = published_titles()
    raw = load_raw(titles, offline)
    failures: dict[str, list[str]] = {i: ["no source page found"] for i in ids if i not in raw}

    def parse_all() -> dict[str, Law]:
        laws = {}
        for law_id in raw.keys() - failures.keys():
            raw[law_id]["page"]["content"] = corrected(law_id, raw[law_id]["page"]["content"])
            page = RawPage(**raw[law_id]["page"])
            try:
                laws[law_id] = parse_page(page, wikisource.page_url(page.title))
                spell_out_references(laws[law_id])
            except Unsupported as e:
                failures[law_id] = [f"unsupported: {e}"]
                continue
            laws[law_id].pending = knesset.pending_amendments(raw[law_id]["register"], laws[law_id].history)
        return laws

    # A new law that fails gets no page, so nothing may link to it: go again without it.
    while True:
        laws = parse_all()
        corpus = corpus_of(on_site | {i: titles[i] for i in laws})
        pages = load_pages(list(laws.values()), corpus, offline)
        for law in laws.values():
            resolve_links(law, corpus, pages, full_titles | {i: x.title for i, x in laws.items()},
                          lambda i: headings_on(PAGES_DIR / f"{i}.md"), page_on_site)
        # Anchors as they will be after this run: new laws from the parse, others from disk.
        link = linker({i: {n.anchor for n in walk(law.body) if n.anchor} for i, law in laws.items()})
        bodies = {i: render_body(law, LABELS, link, nest_history=True) for i, law in sorted(laws.items())}
        rejected = {i: errors for i, body in bodies.items()
                    if (errors := validate(laws[i], raw[i]["page"]["content"], body, i))}
        failures.update(rejected)
        if not rejected.keys() - on_site.keys():
            break

    for law_id, body in bodies.items():
        if law_id in failures:
            continue
        law = laws[law_id]
        sections = sum(n.kind == "section" for n in law.body)
        print(f"ok    {law_id}  {sections:>3} sections  {len(law.history):>3} publications  "
              f"{len(law.pending)} pending  {titles[law_id]}")
        if not dry_run:
            JSON_DIR.mkdir(parents=True, exist_ok=True)
            (JSON_DIR / f"{law_id}.json").write_text(to_json(law), encoding="utf-8")
            (PAGES_DIR / f"{law_id}.md").write_text(
                frontmatter(law, existing_frontmatter(law_id)) + remarks.mark_versions(page_body(law, link)), encoding="utf-8")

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
    ids = args.law_id or sorted(p.stem for p in PAGES_DIR.glob("[0-9]*.md")
                                if not field(existing_frontmatter(p.stem), "missing_text"))  # see missing.py
    return convert(ids, offline=args.offline, dry_run=args.dry_run)


if __name__ == "__main__":
    raise SystemExit(main())
