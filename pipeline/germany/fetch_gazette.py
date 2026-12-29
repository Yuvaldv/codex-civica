#!/usr/bin/env python3
"""Downloads notices of the Bundesanzeiger (official section, since 2012) by their number, such as "BAnz AT 19.08.2021 B5".

  python pipeline/germany/fetch_gazette.py "BAnz AT 19.08.2021 B5" ...     into data/raw/germany/gazette/
  python pipeline/germany/fetch_gazette.py --orders                       every order that the ministry's list names
"""
from __future__ import annotations

import http.cookiejar
import json
import re
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from html import unescape
from pathlib import Path

SITE = "https://www.bundesanzeiger.de/pub/de/amtlicher-teil"
LIST = "https://www.bmas.de/SharedDocs/Downloads/DE/Arbeitsrecht/ave-verzeichnis.pdf?__blob=publicationFile"
RAW = Path(__file__).resolve().parents[2] / "data/raw/germany"
NUMBER = re.compile(r"BAnz\s+AT\s+(\d\d\.\d\d\.(\d{4}))\s*([BV]\d+)")


def opener():
    o = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
    o.addheaders = [("User-Agent", "Mozilla/5.0")]
    return o


def save(day: str, year: str, wanted: set[str]) -> dict[str, dict]:
    """The notices of one issue. The site keeps the open issue in the session, so each issue has a session of its own."""
    o, found = opener(), {}
    page = o.open(f"{SITE}?{urllib.parse.urlencode({'year': year, 'edition': f'BAnz AT {day}'})}", timeout=40).read().decode("utf-8", "replace")
    for row in re.split(r'<div class="row (?:odd|even|)[^"]*">', page):
        number = re.search(r'reference_result">\s*(BAnz AT \S+ \S+)\s*<', row)
        link = re.search(r'<a href="([^"]*)"[^>]*><span[^>]*>(.*?)</span>', row, re.S)
        if not (number and link) or number[1].split()[-1] not in wanted:
            continue
        with o.open(unescape(link[1]), timeout=60) as r:
            data, url = r.read(), r.url
        if not data.startswith(b"%PDF"):
            pdf = re.search(r'(?:href|src|data)="([^"]*\.pdf[^"]*)"', data.decode("utf-8", "replace"))
            if not pdf:
                found[number[1]] = {"error": f"no PDF at {url}"}
                continue
            url = urllib.parse.urljoin(url, urllib.parse.quote(unescape(pdf[1]), safe=":/?=&%#~.-_"))
            data = o.open(url, timeout=60).read()
        if not data.startswith(b"%PDF"):
            found[number[1]] = {"error": f"not a PDF: {url}"}
            continue
        (RAW / "gazette" / f"{number[1]}.pdf").write_bytes(data)
        found[number[1]] = {"title": " ".join(unescape(link[2]).split()), "url": url}
        time.sleep(0.5)
    return found


def main() -> int:
    (RAW / "gazette").mkdir(parents=True, exist_ok=True)
    text = " ".join(sys.argv[1:])
    if "--orders" in sys.argv:
        (RAW / "orders").mkdir(parents=True, exist_ok=True)
        (RAW / "orders/list.pdf").write_bytes(opener().open(LIST, timeout=60).read())
        text += subprocess.run(["pdftotext", "-enc", "UTF-8", "-layout", str(RAW / "orders/list.pdf"), "-"], capture_output=True).stdout.decode("utf-8")
    file = RAW / "gazette/index.json"
    known = json.loads(file.read_text(encoding="utf-8")) if file.exists() else {}
    issues: dict[tuple[str, str], set[str]] = {}
    for day, year, part in NUMBER.findall(text):
        if "url" not in known.get(f"BAnz AT {day} {part}", {}):
            issues.setdefault((day, year), set()).add(part)
    for (day, year), parts in issues.items():
        try:
            got = save(day, year, parts)
        except OSError as error:
            got = {f"BAnz AT {day} {p}": {"error": repr(error)} for p in parts}
        known.update({f"BAnz AT {day} {p}": got.get(f"BAnz AT {day} {p}", {"error": "not in this issue"}) for p in parts})
        file.write_text(json.dumps(known, ensure_ascii=False, indent=1), encoding="utf-8")
        time.sleep(0.5)
    failed = {k: v["error"] for k, v in known.items() if "error" in v}
    print(f"{len(known)} notices known, {len(failed)} failed", *failed.items(), sep="\n")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
