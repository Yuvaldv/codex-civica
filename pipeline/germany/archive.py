#!/usr/bin/env python3
"""Treaties from the archive of the publisher of the Bundesgesetzblatt (https://www.bgbl.de), for which our usual source lacks pages.

  python pipeline/germany/archive.py --list      the missing treaties to fetch, with the names of their files and their titles; see archive.js

The archive has a file for each document instead of one for each issue. scan_treaties.py and treaties.py take it where it is there.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "pipeline"))

from germany.fetch_treaties import RAW  # noqa: E402

FOLDER = RAW / "archive"
LINK = "https://www.bgbl.de/xaver/bgbl/start.xav?startbk=Bundesanzeiger_BGBl&jumpTo="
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
