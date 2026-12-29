#!/usr/bin/env python3
"""The list of everything in Bundesgesetzblatt Teil II 1951-2022, from the open index of OffeneGesetze.de, and its issues.

  python pipeline/germany/fetch_treaties.py --index                 data/raw/germany/bgbl2/index.json
  python pipeline/germany/fetch_treaties.py --issues 2015/35 ...    the PDF files of these issues
"""
from __future__ import annotations

import json
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

RAW = Path(__file__).resolve().parents[2] / "data/raw/germany/bgbl2"
API = "https://api.offenegesetze.de/v1/veroeffentlichung/?format=json&kind=bgbl2&year={}"
KEEP = ("id", "year", "number", "date", "title", "law_date", "page", "pdf_page", "num_pages")


def get(url: str) -> bytes:
    for wait in (2, 8, 20, None):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=60) as r:
                return r.read()
        except OSError:
            if wait is None:
                raise
            time.sleep(wait)
    raise AssertionError("unreachable")


def year(y: int) -> list[dict]:
    out, url, count = {}, API.format(y), None
    while url:
        page = json.loads(get(url))
        count = page["count"] if count is None else count
        out |= {x["id"]: {k: x.get(k) for k in KEEP} for x in page["results"]}
        url = page["next"]
    if len(out) != count:
        print(f"{y}: {len(out)} of {count}", flush=True)
    return list(out.values())


def issue(name: str) -> str | None:
    y, n = name.split("/")
    path = RAW / f"bgbl2_{y}_{n}.pdf"
    if path.exists():
        return None
    try:
        data = get(f"https://media.offenegesetze.de/bgbl2/{y}/bgbl2_{y}_{n}.pdf")
    except OSError as error:
        return f"{name}: {error}"
    if not data.startswith(b"%PDF"):
        return f"{name}: not a PDF"
    path.write_bytes(data)
    return None


def main() -> int:
    RAW.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(3) as pool:
        if "--index" in sys.argv:
            items = [x for y in pool.map(year, range(1951, 2023)) for x in y]
            (RAW / "index.json").write_text(json.dumps(items, ensure_ascii=False, indent=0), encoding="utf-8")
            print(len(items), "items")
        failed = [f for f in pool.map(issue, [a for a in sys.argv[1:] if "/" in a]) if f]
    print(*failed, sep="\n")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
