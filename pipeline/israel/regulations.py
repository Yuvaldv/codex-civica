#!/usr/bin/env python3
"""Regulations, orders and rules -> regulations/israel/<id>.md

  python pipeline/israel/regulations.py --title "תקנות הגנת הצרכן (ביטול עסקה)"
  python pipeline/israel/regulations.py --titles-file titles.txt     # one page name per line
  python pipeline/israel/regulations.py --all [--offline]            # those already on the site

Same source, parser and checks as the laws. What differs:
- The id is the id of the Wikisource page: many regulations have no register number.
- No register says which regulations are in force, so no page claims it. "Repealed" comes
  from the register and "expired" from the text itself.
- The laws a regulation is made under come from its opening words, else from the register.
"""
from __future__ import annotations

import argparse
import json
import logging
import re
import sys
from dataclasses import asdict
from datetime import date
from pathlib import Path

PIPELINE_DIR = Path(__file__).resolve().parent.parent
if str(PIPELINE_DIR) not in sys.path:
    sys.path.insert(0, str(PIPELINE_DIR))

from common.frontmatter import quote, render_frontmatter, split_frontmatter  # noqa: E402
from common.law_markdown import render_body  # noqa: E402
from common.law_model import Law, walk  # noqa: E402
from israel import convert as laws, knesset, remarks, wikisource  # noqa: E402
from israel.openlaw_parser import (  # noqa: E402
    RawPage, Unsupported, all_runs, link_runs, nearest_anchor, parse_page, resolve_links, spell_out_references)
from israel.validate import validate  # noqa: E402

PAGES_DIR = laws.ROOT / "regulations" / "israel"
CORRECTIONS = laws.ROOT / "data" / "corrections" / "israel-regulations.json"
CACHE_DIR = laws.ROOT / "data" / "raw" / "israel" / "regulations"
PREFIX = "regulations/"  # marks a link target that is a regulation, not a law

KINDS = (("תקנות", "תקנות"), ("צו", "צו"), ("כלל", "כללים"), ("אכרז", "אכרזה"), ("הכרז", "אכרזה"),
         ("הודע", "הודעה"), ("הורא", "הוראות"), ("הסכ", "הסכם"), ("היתר", "היתר"), ("הנחי", "הנחיות"), ("תקנון", "תקנון"),
         ("נוהל", "נוהל"), ("החלט", "החלטה"), ("מנשר", "מנשר"), ("קביע", "קביעה"), ("רשיון", "רישיון"), ("רשימ", "רשימה"))
_MONTHS = {m: i for i, m in enumerate(
    "ינואר פברואר מרץ אפריל מאי יוני יולי אוגוסט ספטמבר אוקטובר נובמבר דצמבר".split(), 1)}
_CONSENT = re.compile(r"\bו?(?:באישור|בהסכמ|בהתייעצות|לאחר)")
NEVER_ENABLING = ("2000037", "2000953", "2001297")  # approval by the Knesset; powers inherited in 1948 (two laws)
RARELY_ENABLING = ("2000479", "2000040")  # Penal Law: approval of penalties; Basic Law: The Government: moved powers
ENABLED_BY = {"316500": ["2000037"]}  # the Knesset's rules are made under Basic Law: The Knesset, section 19
_LIMIT = re.compile(r"(?:תוקפ[םןו]\s+של\s+(?:תקנות|צו|כללים|הוראות)\s+(?:אלה|אלו|זה)"
                    r"|(?:תקנות|צו|כללים|הוראות)\s+(?:אלה|אלו|זה)\s+(?:י?עמדו|יעמוד)\s+בתוק\w+)[^\n]*?\bעד\b[^\n]*")


def kind_of(title: str) -> str:
    return next((k for start, k in KINDS if title.startswith(start)), "חקיקת משנה")


def expiry(content: str) -> tuple[bool, str]:
    """(over by its own text, last day if stated). Unclear wording counts as not over."""
    text = re.sub(r"<!--.*?-->", "", content, flags=re.S)
    if re.search(r"^:*\s*\(\((?:תקנות|צו|כללי)\s[^\n]*?\sפקע[וה]?\s", text, re.M):
        return True, ""
    for m in _LIMIT.finditer(text):
        after = text[m.end():].lstrip().split("\n", 1)[0]
        if re.search(r"הוארכ?ך?", m[0] + after):
            return False, ""
        days = [date(int(y), _MONTHS[mo], int(d)).isoformat()
                for d, mo, y in re.findall(r"\((\d{1,2}) ב(\w+) (\d{4})\)", m[0]) if mo in _MONTHS]
        if days and max(days) < date.today().isoformat():
            return True, max(days)
    return False, ""


def fetch(titles: list[str]) -> list[str]:
    """Download source pages and their register records; returns ids."""
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    pages = wikisource.fetch_titles(titles)
    numbers = {p.page_id: m[1] for p in pages if (m := re.search(r"^<מאגר תקן (\d+)", p.content, re.M))}
    register = knesset.secondary(sorted(set(numbers.values())))
    for p in pages:
        record = {"page": asdict(p), "register": register.get(numbers.get(p.page_id))}
        (CACHE_DIR / f"{p.page_id}.json").write_text(json.dumps(record, ensure_ascii=False), encoding="utf-8")
    found = {p.title for p in pages}
    for t in titles:
        if t not in found:
            print(f"FAIL  {t}\n        no source page found (missing, or a redirect)")
    return [p.page_id for p in pages]


def headings_of(law_id: str) -> list:
    if law_id.startswith(PREFIX):
        return laws.headings_on(PAGES_DIR / f"{law_id.removeprefix(PREFIX)}.md")
    return laws.headings_on(laws.PAGES_DIR / f"{law_id}.md")


def linker(anchors: dict[str, set[str]]):
    """anchors: id of a regulation -> its anchors as they will be after this run. Others are read from the site."""
    to_law = laws.linker({})

    def link(run):
        if run.law and run.law.startswith(PREFIX):
            i = run.law.removeprefix(PREFIX)
            if i not in anchors:
                page = PAGES_DIR / f"{i}.md"
                anchors[i] = set(re.findall(r'<span id="([^"]+)"', page.read_text(encoding="utf-8"))) if page.exists() else set()
            section = nearest_anchor(run.section, anchors[i])
            return f"./{i}.md" + (f"#{section}" if section else "")
        href = to_law(run)
        return "../../laws/israel/" + href[2:] if run.law and href else href
    return link


def enabling_laws(law: Law, register: dict | None) -> list[str]:
    """Laws cited as the source of power: those before the approvals and consultations."""
    cited = []
    for run in (r for _, runs in all_runs(law.preamble) for r in runs):
        # A law that has got a new name since is known by the address of its source.
        cites = run.law or laws.on_this_site().get(run.url or "", PREFIX).removeprefix("laws/israel/")
        if run.kind == "link" and not cites.startswith((PREFIX, "regulations/", *NEVER_ENABLING)):
            cited.append(cites)
        elif cited and run.kind == "text" and _CONSENT.search(run.text):
            break
    known = [i for i in (register or {}).get("laws", []) if (laws.PAGES_DIR / f"{i}.md").exists()]
    main = [i for i in cited if i not in RARELY_ENABLING]
    return list(dict.fromkeys(main or cited)) or known


def frontmatter(law: Law, name: str, record: dict, enabling: list[str]) -> str:
    register = record["register"] or {}
    category = next((c for i in enabling if (c := laws.field(laws.existing_frontmatter(i), "category"))), "")
    over, last_day = expiry(record["page"]["content"])
    kind = kind_of(name)
    lines = [f"title_he: {quote(name)}", f"title: {quote(name)}", f"sidebar_label: {quote(name)}",
             "hide_table_of_contents: true", f"kind: {kind}"]
    if register.get("id"):
        lines.append(f"register_id: {register['id']}")
    if register.get("published"):
        lines.append(f"publication_date: {register['published']}")
    if register.get("booklet"):
        lines.append(f"gazette_booklet: {quote(register['booklet'])}")
    if category:
        lines.append(f"category: {category}")
    if enabling:
        lines += ["enabling_laws:", *(f'  - "{i}"' for i in enabling)]
    if "הוראת שעה" in law.title:
        lines.append("temporary: true")
    if register.get("repealed"):
        lines.append("repealed: true")
    elif over:
        lines.append("expired: true")
        if last_day:
            lines.append(f"expired_on: {last_day}")
    lines += [
        "description: " + quote(f"{law.title}: נוסח משולב הכולל תיקונים, עם קישורים לחוק המסמיך, "
                                "לקריאה חינם ב-Codex Civica."),
        "text_version: consolidated",
        f"source_name: {quote(law.source.name)}", f"source_url: {quote(law.source.url)}",
        f"source_revision: {quote(law.source.revision)}", f"source_revised_at: {quote(law.source.revised_at)}",
        f"source_licence: {quote(law.source.licence)}", "generated_by: pipeline/israel/regulations.py"]
    return render_frontmatter(lines)


def page_body(law: Law, link) -> str:
    """As it is checked, but with the editor's remarks on the wording at the end."""
    labels = laws.LABELS | {"asides": remarks.HEADING}
    return render_body(law, labels, link, nest_history=True, aside=remarks.is_remark)


def convert(ids: list[str], *, offline: bool = False, dry_run: bool = False) -> int:
    records = {i: json.loads((CACHE_DIR / f"{i}.json").read_text(encoding="utf-8")) for i in ids}
    for i, record in records.items():
        record["page"]["content"] = laws.corrected(i, record["page"]["content"], CORRECTIONS)
    failures: dict[str, list[str]] = {}
    law_names = {p.stem: laws.field(laws.existing_frontmatter(p.stem), "title_he")
                 for p in laws.PAGES_DIR.glob("[0-9]*.md")}
    fronts = {p.stem: split_frontmatter(p.read_text(encoding="utf-8"))[0] for p in PAGES_DIR.glob("[0-9]*.md")}
    on_site = {i: laws.field(fm, "title_he") for i, fm in fronts.items() if not laws.field(fm, "missing_text")}
    # A new regulation that fails gets no page, so nothing may link to it: go again without it.
    while True:
        parsed: dict[str, Law] = {}
        for i in sorted(records.keys() - failures.keys()):
            page = RawPage(**records[i]["page"])
            try:
                parsed[i] = parse_page(page, wikisource.page_url(page.title))
                parsed[i].id = i
            except Unsupported as e:
                failures[i] = [f"unsupported: {e}"]
        names = on_site | {i: records[i]["page"]["title"] for i in parsed}
        corpus = laws.corpus_of(law_names | {PREFIX + i: t for i, t in names.items()})
        # The register and the text may spell a law's name differently (חפשי, חופשי).
        corpus = laws.corpus_of(laws.published_titles()) | corpus
        for law in parsed.values():
            spell_out_references(law)
        external = laws.load_pages(list(parsed.values()), corpus, offline)
        full = laws.published_titles() | {PREFIX + i: x.title for i, x in parsed.items()}
        for law in parsed.values():
            resolve_links(law, corpus, external, full, headings_of, laws.page_on_site)
        link = linker({i: {n.anchor for n in walk(law.body) if n.anchor} for i, law in parsed.items()})
        bodies = {i: render_body(law, laws.LABELS, link, nest_history=True) for i, law in parsed.items()}
        rejected = {i: errors for i, body in bodies.items()
                    if (errors := validate(parsed[i], records[i]["page"]["content"], body, i,
                                               needs_sections=False))}  # a short order may have none
        failures.update(rejected)
        if not rejected.keys() - on_site.keys():
            break

    for i, body in bodies.items():
        if i in failures:
            continue
        enabling = ENABLED_BY.get(i) or enabling_laws(parsed[i], records[i]["register"])
        fm = frontmatter(parsed[i], records[i]["page"]["title"], records[i], enabling)
        print(f"ok    {i}  {','.join(enabling) or '-':<16}  {parsed[i].title}")
        if not dry_run:
            PAGES_DIR.mkdir(parents=True, exist_ok=True)
            (PAGES_DIR / f"{i}.md").write_text(fm + remarks.mark_versions(page_body(parsed[i], link)), encoding="utf-8")
    for i, errors in sorted(failures.items()):
        print(f"FAIL  {i}  {records[i]['page']['title']}", *errors, sep="\n        ")
    print(f"{len(ids) - len(failures)} converted, {len(failures)} failed")
    return 1 if failures else 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    which = parser.add_mutually_exclusive_group(required=True)
    which.add_argument("--title", action="append", help="repeatable")
    which.add_argument("--titles-file", type=Path)
    which.add_argument("--all", action="store_true", help="every regulation already on the site")
    parser.add_argument("--offline", action="store_true", help="use cached downloads only")
    parser.add_argument("--dry-run", action="store_true", help="parse and validate, write nothing")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    if args.all:
        titles = [laws.field(split_frontmatter(p.read_text(encoding="utf-8"))[0], "title_he")
                  for p in PAGES_DIR.glob("[0-9]*.md")]
    else:
        titles = args.title or [t for t in args.titles_file.read_text(encoding="utf-8").splitlines() if t.strip()]
    if args.offline:
        ids = [p.stem for p in CACHE_DIR.glob("*.json")
               if json.loads(p.read_text(encoding="utf-8"))["page"]["title"] in set(titles)]
    else:
        ids = fetch(titles)
    return convert(sorted(ids), offline=args.offline, dry_run=args.dry_run)


if __name__ == "__main__":
    raise SystemExit(main())
