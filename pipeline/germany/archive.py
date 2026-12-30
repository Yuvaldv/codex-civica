#!/usr/bin/env python3
"""Treaties from the archive of the publisher of the Bundesgesetzblatt (https://www.bgbl.de), for which our usual source lacks pages.

  python pipeline/germany/archive.py --list      the missing treaties to fetch, with the names of their files and their titles; see archive.js

The archive has a file for each document instead of one for each issue. scan_treaties.py and treaties.py take it where it is there.
Of an old document that ends on a page on which the next one begins, the archive lacks that page: nothing in the file says so.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "pipeline"))

from germany.fetch_treaties import RAW  # noqa: E402

FOLDER = RAW / "archive"
LINK = "https://www.bgbl.de/xaver/bgbl/start.xav?startbk=Bundesanzeiger_BGBl&jumpTo="
# Files whose last page does not show that the treaty ends there; each was looked at. Our usual source does not have the page after it either.
CUT = {f"bgbl2-{x}" for x in """
1961-14-1 1961-17-3 1962-11-3 1962-17-23 1962-25-1 1962-30-3 1962-34-6 1962-35-6 1963-10-1 1963-13-6 1963-16-7 1963-25-1 1963-26-3
1963-26-5 1963-30-7 1963-48-1 1964-6-5 1964-6-6 1964-42-22 1965-26-3 1965-50-5 1966-46-2 1966-48-1 1968-2-3 1968-3-2 1968-3-3 1968-5-6
1968-10-2 1968-20-2 1968-24-1 1968-25-2 1968-32-1 1968-55-5 1969-3-3 1969-25-3 1969-45-1 1969-49-2 1969-64-6 1969-71-5 1994-63-21
""".split()}
# Pages that are printed empty, between two parts of a treaty or on the back of a map; each was looked at.
BLANK = {"bgbl2-1956-36-3": {10}, "bgbl2-1958-19-3": {11}, "bgbl2-1973-25-2": {75}, "bgbl2-1974-28-2": {21}, "bgbl2-1962-32-0": {210},
         "bgbl2-1960-54-1": {8}, "bgbl2-1952-16-1": {166}, "bgbl2-1956-3-1": {198}}
LACKS = re.compile(r"the source has only|is empty in the source|the (?:beginning|end) was not found")


def name(x: dict) -> str:
    """The archive names a file after the page on which the document begins, with a letter if several begin there."""
    if (other := FOLDER / f"{x['id']}.name").exists():
        return other.read_text(encoding="utf-8")
    return f"bgbl2{x['year'] % 100:02}s{x['page']:04}.pdf"


def path_of(x: dict) -> Path:
    own = FOLDER / f"{x['id']}.pdf"
    return own if own.exists() else RAW / f"bgbl2_{x['year']}_{x['number']}.pdf"


def within(x: dict, issue: list[dict], length: int) -> tuple[dict, list[dict]]:
    """The entry and the ones that begin in its file, with their pages in that file."""
    if path_of(x).parent != FOLDER:
        return x, issue
    here = [{**y, "pdf_page": y["page"] - x["page"] + 1} for y in issue if y["page"] and 0 <= y["page"] - x["page"] < length]
    here.sort(key=lambda y: (y["pdf_page"], y["id"] != x["id"], int(y["id"].rsplit("-", 1)[1])))
    return next(y for y in here if y["id"] == x["id"]), here


def printed(pdf: Path) -> dict[int, int]:
    """Printed page number -> page of the PDF, from the text layer: only numbers that two pages in a row agree on, and the page before them."""
    text = subprocess.run(["pdftotext", "-layout", str(pdf), "-"], capture_output=True, text=True).stdout.split("\f")
    tops = [{int(n) for n in re.findall(r"(?<!\d)\d{1,4}(?!\d)", " ".join(p.split("\n")[:5]))} for p in text]
    found = {n: k for k, (a, b) in enumerate(zip(tops, tops[1:]), 2) for n in b if n - 1 in a and not 1949 < n < 2024}
    found = {n - 1: k - 1 for n, k in found.items()} | found
    return found | {n - 1: 1 for n, k in found.items() if k == 2}  # the title page has its number elsewhere


def main() -> None:
    from germany import missing, treaties
    failed = {}
    for report in ("failed.json", "scans-failed.json"):
        if (RAW / report).exists():
            failed.update(json.loads((RAW / report).read_text(encoding="utf-8")))
    for (year, _), issue in sorted(treaties.entries()[1].items(), reverse=True):
        for x in issue:
            page = missing.TREATIES / f"{x['id']}.md"
            if not (1949 < year < 2023 and x["page"] and treaties.kind_of(x["title"]) and page.exists() and missing.is_missing(page)):
                continue
            usual = RAW / f"bgbl2_{year}_{x['number']}.pdf"
            if not usual.exists() or treaties.pages(usual) == 1 or any(LACKS.search(e) for e in failed.get(x["id"], [])):
                print(x["id"], name(x), x["title"])


if __name__ == "__main__":
    main()
