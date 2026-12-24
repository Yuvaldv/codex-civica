#!/usr/bin/env python3
"""The official files of the laws: what the Knesset published, as text.

  python pipeline/israel/official.py            download what is missing, for every law on the site

Every publication that a law's history links to is a PDF on the Knesset's file server, and all of them,
scans included, have a layer of text. Only the text is kept, in data/raw/israel/official/: once as poppler
orders it, and once line by line as printed, where a marginal title is a line of its own.
"""
from __future__ import annotations

import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from common import law_model  # noqa: E402
from israel import convert as laws  # noqa: E402

DATA_DIR = laws.ROOT / "data" / "laws" / "israel"
CACHE_DIR = laws.ROOT / "data" / "raw" / "israel" / "official"
SERVER = "https://fs.knesset.gov.il/"
_PARTS = "\n\f\f\n"


def is_official(url: str | None) -> bool:
    return bool(url) and url.startswith(SERVER)


def _cached(url: str) -> Path:
    return CACHE_DIR / (url.rsplit("/", 1)[-1] + ".txt")


def fetch(url: str) -> str | None:
    """Downloads one file and keeps its text; returns what went wrong."""
    target = _cached(url)
    if target.exists():
        return None
    for attempt in range(3):
        try:
            request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            data = urllib.request.urlopen(request, timeout=60).read()
            break
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return "404"
            error = str(e)
        except OSError as e:
            error = str(e)
        time.sleep(2 * (attempt + 1))
    else:
        return error
    with tempfile.NamedTemporaryFile(suffix=".pdf") as f:
        f.write(data)
        f.flush()
        parts = [subprocess.run(["pdftotext", *options, f.name, "-"], capture_output=True, text=True)
                 for options in ([], ["-raw"])]
    if any(p.returncode for p in parts):
        return "not a readable PDF"
    partial = target.with_suffix(".part")
    partial.write_text(_PARTS.join(p.stdout for p in parts), encoding="utf-8")
    partial.replace(target)
    return None


def lines(url: str) -> tuple[list[str], list[str]] | None:
    """The lines of a file in both orders; None when it could not be had."""
    path = _cached(url)
    if not path.exists():
        return None
    flowing, printed = path.read_text(encoding="utf-8").split(_PARTS, 1)
    # In the second order poppler gives the words of a line from left to right.
    return flowing.split("\n"), [" ".join(reversed(line.split())) for line in printed.split("\n")]


def main() -> int:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    urls = sorted({a.url for p in DATA_DIR.glob("*.json") for a in law_model.load(p).history if is_official(a.url)})
    missing = [u for u in urls if not _cached(u).exists()]
    print(f"{len(urls)} files, {len(missing)} to download", flush=True)
    failed = 0
    with ThreadPoolExecutor(6) as pool:
        for n, (url, error) in enumerate(zip(missing, pool.map(fetch, missing)), 1):
            if error:
                failed += 1
                print(f"FAIL  {url}  {error}", flush=True)
            if n % 500 == 0:
                print(n, flush=True)
    print(f"done, {failed} failed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
