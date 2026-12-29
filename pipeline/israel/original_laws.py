#!/usr/bin/env python3
"""Laws that have no consolidated text in our sources: the text as published in ספר החוקים.

  python pipeline/israel/original_laws.py     # data/missing/laws/<id>.md -> laws/israel/<id>.md; before missing.py

The texts in `data/missing/laws/` were read from the Knesset's own files (`booklet.py` makes a first draft) and
compared with every page of them by eye. `text_version: as_enacted` makes the site say that amendments are not in
the text. A law leaves this folder when a consolidated text is found or made.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from common.frontmatter import quote, render_frontmatter  # noqa: E402
from israel import convert as laws  # noqa: E402

TEXTS = laws.ROOT / "data" / "missing" / "laws"
FILES = laws.ROOT / "data" / "missing" / "israel-laws.json"
SCANNED = {"2000254", "2000256", "2000258", "2000822", "2001420", "2000863", "2001275"}  # the others are files with text


def page(law_id: str, body: str, publications: list[dict]) -> str:
    name = laws.in_force()[law_id]["name"]
    gazette = "בעתון הרשמי" if laws.in_force()[law_id]["published"] < "1948" else "בספר החוקים"
    original = next(p for p in publications if p["original"] and p["files"])
    front = laws.new_frontmatter(law_id).strip().strip("-").strip("\n").split("\n")
    front += ["description: " + quote(f"{name}: הנוסח המקורי כפי שפורסם {gazette}, לקריאה חינם ב-Codex Civica."),
              "text_version: as_enacted", f"source_url: {quote(original['files'][0])}",
              *["scanned: true"] * (law_id in SCANNED), "generated_by: pipeline/israel/original_laws.py"]
    if amendments := [p for p in publications if not p["original"]]:
        front.append("amendments:")
        for p in amendments:
            front += [f"  - name: {quote(p['name'])}", *[f"    url: {quote(p['files'][0])}"] * bool(p["files"])]
    body = re.sub(r"^(## (\d+[א-ת]?\d?)\\\\?\..*)$", r'\1 <span id="section-\2" />', body, flags=re.M)
    return render_frontmatter(front) + f"# {name}\n\n{body}"


def main() -> int:
    files = json.loads(FILES.read_text(encoding="utf-8"))
    for text in sorted(TEXTS.glob("*.md")):
        target = laws.PAGES_DIR / text.name
        if target.exists() and "\ntext_version: consolidated\n" in target.read_text(encoding="utf-8"):
            print(f"{text.stem}: there is a consolidated text now")
            continue
        target.write_text(page(text.stem, text.read_text(encoding="utf-8"), files[text.stem]), encoding="utf-8")
    print(f"{len(list(TEXTS.glob('*.md')))} laws as published")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
