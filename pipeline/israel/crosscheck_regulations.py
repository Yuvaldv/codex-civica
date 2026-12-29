#!/usr/bin/env python3
"""Compares the regulations on the site with the booklets of the gazette that they cite. It changes no text: it reports,
and with every regulation compared it writes data/crosscheck/israel-regulations.json, from which the pages say how they compared.

  python pipeline/israel/crosscheck_regulations.py [id ...]     default: every regulation

It is the comparison of `crosscheck.py`, with the texts of the booklets in data/raw/israel/gazette/text:
<series>-<number>.json.gz, {url, date, pages: [the page's text as `pdftotext -layout` gives it]}.
A page with a text of less than 60 letters counts as a page without a text, and its booklet as one without a file.
The hidden text of the booklets is often wrong itself (a scan read by a machine: 30 becomes 50), so a page shows how many
places are open and not a list of differences; slips of ours that a person confirmed are in data/corrections/israel-regulations.json.
"""
from __future__ import annotations

import gzip
import json
import re
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from israel.openlaw_parser import parse_page  # noqa: E402
from israel.wikisource import RawPage, page_url  # noqa: E402
from israel import crosscheck, regulations  # noqa: E402
from israel.gazette import FILES, booklets  # noqa: E402

TEXTS = crosscheck.official.laws.ROOT / "data" / "raw" / "israel" / "gazette" / "text"
REPORT = crosscheck.official.laws.ROOT / "data" / "raw" / "israel" / "crosscheck-regulations.json"
PUBLISHED = crosscheck.official.laws.ROOT / "data" / "crosscheck" / "israel-regulations.json"
_MARKS = re.compile("[\u200e\u200f\u202a-\u202e\u2066-\u2069]")


@lru_cache(None)
def names() -> dict[str, str]:
    return {FILES + document: f"{series}-{number}" for series, of in booklets().items() for number, (_, document) in of.items()}


def orders(pages: list[str]) -> tuple[list[str], list[str]]:
    """The lines across the page, and the lines with what stands in the margin taken out and put at the page's end."""
    whole, body = [], []
    for page in pages:
        aside = []
        for line in _MARKS.sub("", page).split("\n"):
            whole.append(line)
            parts = re.split(r" {4,}", line.strip())
            main = max(parts, key=len)
            body.append(main)
            aside += [p for p in parts if p is not main]
        body += aside
    return whole, body


@lru_cache(24)
def booklet(url: str) -> crosscheck.File | None:
    path = TEXTS / f"{names().get(url)}.json.gz"
    if not path.exists():
        return None
    data = json.loads(gzip.decompress(path.read_bytes()))
    letters = [len(re.findall("[א-ת]", p)) for p in data["pages"]]
    if data["url"] != url or not letters or max(letters) < 60 or sum(n < 60 for n in letters) > 0.3 * len(letters):
        return None
    words = re.findall("[א-ת]{2,}", " ".join(data["pages"]))
    if sum(w[0] in "םןךףץ" for w in words) > 0.03 * len(words):  # the file's table of characters is wrong
        return None
    file = crosscheck.File("0/0", [crosscheck.read(lines, crosscheck._ours) for lines in orders(data["pages"])])
    file.url, file.scan = url, data["date"] < "2000"
    return file


def parse(number: str):
    record = json.loads((regulations.CACHE_DIR / f"{number}.json").read_text(encoding="utf-8"))
    record["page"]["content"] = regulations.laws.corrected(number, record["page"]["content"], regulations.CORRECTIONS)
    page = RawPage(**record["page"])
    return parse_page(page, page_url(page.title))


def letters(text: str) -> str:
    return " ".join(re.findall("[א-ת]+", re.sub("[\"'״׳]", "", text)))


def headings(number: str) -> str:
    """The titles of the sections. In the booklet they stand in the margin, and its text has them in the middle of a line."""
    page = (regulations.PAGES_DIR / f"{number}.md").read_text(encoding="utf-8")
    return " | ".join(letters(line) for line in page.split("\n") if line.startswith("#"))


def check(number: str) -> dict | None:
    try:
        law = parse(number)
    except regulations.Unsupported:
        return None
    history = [a for a in law.history if not a.struck]
    urls = list(dict.fromkeys(a.url for a in history if a.url))
    files = [f for u in urls if (f := booklet(u))]
    have = {f.url for f in files}
    out = {"id": number, "title": law.title, "publications": len(history), "files": len(files),
           "without_file": sum(a.url not in have for a in history), "words": 0, "open": 0, "classes": Counter(), "findings": []}
    if not files:
        return out
    titles = headings(number)
    for section, amended, clause in crosscheck.clauses(law.preamble + law.body):
        text = crosscheck.read([clause])
        out["words"] += len(text.words)
        for kind, ours, theirs in crosscheck.compare(text, files, crosscheck._known):
            if kind == "missing" and letters(theirs or "") in titles:
                kind = "margin"
            out["open"] += kind == "number" or kind != "missing" and kind in crosscheck.FINDINGS or kind == "scan" or kind == "missing" and not amended
            if kind == "not_found" and out["without_file"]:
                kind = "no_file"
            elif amended and kind in ("missing", "number"):
                kind = "amended"
            out["classes"][kind] += 1
            if kind in ("scan", "amended") and theirs and len(ours) < 200:
                out.setdefault("hints", []).append([section, kind, ours, theirs])
            finding = {"section": section, "amended": amended, "class": kind, "ours": ours, "official": theirs}
            if kind in crosscheck.FINDINGS and finding not in out["findings"]:
                out["findings"].append(finding)
    return out


def main() -> int:
    ids = [a for a in sys.argv[1:] if a.isdigit()] or sorted(
        p.stem for p in regulations.PAGES_DIR.glob("[0-9]*.md") if (regulations.CACHE_DIR / f"{p.stem}.json").exists())
    with ProcessPoolExecutor(initializer=crosscheck._start) as pool:
        results = [r for r in pool.map(check, ids, chunksize=8) if r]
    REPORT.write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")
    if len(sys.argv) == 1:
        PUBLISHED.write_text(json.dumps({r["id"]: [r["publications"], r["without_file"], r["open"]] for r in results if r["files"]},
                                        separators=(",", ":")).replace("],", "],\n") + "\n", encoding="utf-8")
    classes = sum((Counter(r["classes"]) for r in results), Counter())
    print(f"{len(results)} regulations, {sum(r['words'] for r in results)} words", dict(classes))
    print(f"{sum(bool(r['files']) for r in results)} have a file, {sum(not r['without_file'] for r in results)} every publication,"
          f" {sum(not r['without_file'] and not r['findings'] for r in results)} of them without a finding")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
