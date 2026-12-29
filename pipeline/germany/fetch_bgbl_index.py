#!/usr/bin/env python3
"""The titles of the issues of Bundesgesetzblatt Teil II since 2023, from the lists of recht.bund.de (150 pages, 30 seconds apart).

  python pipeline/germany/fetch_bgbl_index.py      into data/raw/germany/bgbl/teil2.json; goes on where it stopped
"""
from __future__ import annotations

import html
import json
import re
import sys
import time
import urllib.request
from pathlib import Path

OUT = Path(__file__).resolve().parents[2] / "data/raw/germany/bgbl/teil2.json"
URL = "https://www.recht.bund.de/de/bundesgesetzblatt/bgbl-2/bgbl-2_node.html?gtp=211336_Dokumente%253D{}"


def main() -> int:
    state = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {"page": 0, "titles": {}}
    while True:
        page = state["page"] + 1
        for attempt in range(5):
            try:
                with urllib.request.urlopen(urllib.request.Request(URL.format(page), headers={"User-Agent": "Mozilla/5.0"}), timeout=60) as r:
                    text = r.read().decode("utf-8")
                break
            except OSError as error:
                print(page, repr(error), flush=True)
                if attempt == 4:
                    return 1
                time.sleep(60 * (attempt + 1))
        found = {}
        for number, label in re.findall(r'<a[^>]*href="[^"]*bgbl/2/(\d{4}/\d+)/[^"]*"[^>]*>([\s\S]*?)</a>', text):
            title = " ".join(html.unescape(re.sub(r"<[^>]*>", " ", label)).split())
            if len(title) > len(found.get(number, "")):
                found[number] = title
        new = {k: v for k, v in found.items() if k not in state["titles"]}
        print(page, len(found), len(new), next(iter(found.items()), None), flush=True)
        if not new:
            return 0
        state = {"page": page, "titles": state["titles"] | found}
        OUT.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")
        time.sleep(30)


if __name__ == "__main__":
    sys.exit(main())
