#!/usr/bin/env python3
"""Reads the scanned treaties and extension orders with Google Vision -> data/ocr/israel/<collection>/<name>.json.gz

    python pipeline/israel/scan.py treaties --limit 10

A file is downloaded, read and deleted; one that was read before is skipped. See `common/vision.py` for what is kept.
"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from common.vision import Budget, read_pdf  # noqa: E402
from israel.web import USER_AGENT  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
KEPT = ROOT / "data" / "ocr" / "israel"


def files_of(collection: str) -> list[tuple[str, str]]:
    listed = json.loads((ROOT / collection / "israel" / "without-text.json").read_text(encoding="utf-8"))
    if collection == "extension-orders":
        return [(o["id"], o["url"]) for o in listed]
    return [(f"{t['id']}__{k}", url) for t in listed for k, url in enumerate(t["files"]) if url.lower().endswith(".pdf")]


def one(collection: str, name: str, url: str, budget: Budget) -> int:
    kept = KEPT / collection / f"{name}.json.gz"
    if kept.exists():
        return 0
    with tempfile.TemporaryDirectory() as folder:
        pdf = Path(folder) / "file.pdf"
        for wait in (5, 20, None):
            try:
                with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": USER_AGENT}), timeout=120) as answer:
                    pdf.write_bytes(answer.read())
                break
            except OSError:
                if wait is None:
                    raise
                time.sleep(wait)
        return len(read_pdf(pdf, kept, budget, ["iw", "en"]))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("collection", choices=["treaties", "extension-orders"])
    parser.add_argument("--limit", type=int, help="only so many files")
    parser.add_argument("--max-pages", type=int, default=21500, help="never pay for more, over all runs")
    args = parser.parse_args()
    KEPT.mkdir(parents=True, exist_ok=True)
    budget = Budget(KEPT / "pages-read.txt", args.max_pages)
    jobs = [j for j in files_of(args.collection) if not (KEPT / args.collection / f"{j[0]}.json.gz").exists()][:args.limit]
    pages = failed = 0
    start = time.time()
    with ThreadPoolExecutor(14) as pool:
        waiting = {pool.submit(one, args.collection, *j, budget): j for j in jobs}
        for n, done in enumerate(as_completed(waiting), 1):
            try:
                pages += done.result()
            except Exception as e:  # noqa: BLE001 - the next run tries this file again
                failed += 1
                print(f"FAIL {waiting[done][0]}: {str(e)[:200]}", flush=True)
            if n % 25 == 0:
                print(f"{n}/{len(jobs)} files, {pages} pages, {time.time() - start:.0f}s", flush=True)
    print(f"done: {len(jobs)} files, {pages} pages, {failed} failed, {time.time() - start:.0f}s")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
