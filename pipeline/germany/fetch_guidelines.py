#!/usr/bin/env python3
"""Downloads the administrative guidelines (Verwaltungsvorschriften) of the federal ministries.

  python pipeline/germany/fetch_guidelines.py            what is new; --all: everything again

Source: https://www.verwaltungsvorschriften-im-internet.de (Bundesregierung and juris). Its robots.txt allows all.
"""
from __future__ import annotations

import json
import re
import sys
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from html import unescape
from pathlib import Path

BASE = "https://www.verwaltungsvorschriften-im-internet.de/"
RAW = Path(__file__).resolve().parents[2] / "data/raw/germany/guidelines"


def get(name: str) -> bytes:
    for wait in (2, 10, None):
        try:
            with urllib.request.urlopen(urllib.request.Request(BASE + name, headers={"User-Agent": "Mozilla/5.0"}), timeout=40) as r:
                return r.read()
        except OSError as error:
            if wait is None or getattr(error, "code", 0) == 404:
                raise
            time.sleep(wait)
    raise AssertionError("unreachable")


def main() -> int:
    RAW.mkdir(parents=True, exist_ok=True)
    listed: dict[str, dict] = {}
    for part in sorted(set(re.findall(r'href="\./(Teilliste[^"]*)"', get("erlassstellen.html").decode("latin-1")))):
        page = get(part).decode("latin-1")
        issuer = " ".join(unescape(re.sub(r"<[^>]*>", " ", re.search(r"<h1[^>]*>(.*?)</h1>", page, re.S)[1])).split()).split("Teilliste ")[-1]
        for ident, title in re.findall(r'href="\./(bsvwvbund_[^"]*)\.html?"[^>]*>(.*?)</a>', page, re.S):
            title = re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]*>", " ", title))).strip()
            listed.setdefault(ident, {"title": title, "issuer": issuer})
    (RAW / "index.json").write_text(json.dumps(listed, ensure_ascii=False, indent=1), encoding="utf-8")
    wanted = [i for i in listed if "--all" in sys.argv or not (RAW / f"{i}.htm").exists()]

    def save(ident: str) -> str | None:
        try:
            (RAW / f"{ident}.htm").write_bytes(get(ident + ".htm"))
        except OSError as error:
            return f"{ident}: {error}"
        return None
    with ThreadPoolExecutor(4) as pool:
        failed = [f for f in pool.map(save, wanted) if f]
    # The annexes and pictures that the texts link to.
    own = re.compile(r'<(?:a|img)[^>]*?(?:href|src)="((?!https?:|mailto:|#|img/lay|Teilliste|index|impressum|datenschutz|barriere|feedback)[^"#]+)', re.I)

    def named_in(pages: list[Path]) -> set[str]:
        found = {unescape(f).removeprefix("./") for p in pages if p.exists() for f in own.findall(p.read_bytes().decode("latin-1"))}
        return {f for f in found if ":" not in f and ".." not in f and not f.startswith("bsvwvbund")}

    def attach(name: str) -> str | None:
        path = RAW / "files" / name
        if path.exists() and "--all" not in sys.argv:
            return None
        try:
            data = get(urllib.parse.quote(name))
        except OSError as error:
            return f"{name}: {error}"
        if data[:200].lstrip().lower().startswith(b"<!doctype") and not re.search(r"\.html?$", name):
            return f"{name}: a page instead of the file"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return None
    files: set[str] = set()
    new = named_in([RAW / f"{i}.htm" for i in listed])
    while new:  # an annex may name further annexes and pictures
        files |= new
        with ThreadPoolExecutor(4) as pool:
            failed += [f for f in pool.map(attach, sorted(new)) if f]
        new = named_in([RAW / "files" / f for f in new if re.search(r"\.html?$", f)]) - files
    print(f"{len(files)} annexes and pictures")
    print(f"{len(listed)} listed, {len(wanted)} downloaded, {len(failed)} failed", *failed, sep="\n")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
