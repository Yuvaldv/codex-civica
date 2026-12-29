#!/usr/bin/env python3
"""Downloads issues of the Bundesgesetzblatt since 2023 from recht.bund.de: "1/2024/144" is Teil I, 2024, Nr. 144.

  python pipeline/germany/fetch_bgbl.py 1/2024/144 2/2025/12 ...      into data/raw/germany/bgbl/

The robots.txt of the site asks for 30 seconds between two requests, so this keeps to that.
"""
from __future__ import annotations

import sys
import time
import urllib.request
from pathlib import Path

RAW = Path(__file__).resolve().parents[2] / "data/raw/germany/bgbl"
URL = "https://www.recht.bund.de/bgbl/{}/regelungstext.pdf?__blob=publicationFile"


def main() -> int:
    RAW.mkdir(parents=True, exist_ok=True)
    failed, asked = [], False
    for number in sys.argv[1:]:
        path = RAW / f"bgbl_{number.replace('/', '_')}.pdf"
        if path.exists():
            continue
        if asked:
            time.sleep(30)
        asked = True
        try:
            with urllib.request.urlopen(urllib.request.Request(URL.format(number), headers={"User-Agent": "Mozilla/5.0"}), timeout=60) as r:
                data = r.read()
            if not data.startswith(b"%PDF"):
                raise OSError("not a PDF")
            path.write_bytes(data)
            print("ok", number, len(data), flush=True)
        except OSError as error:
            failed.append(number)
            print("FAILED", number, error, flush=True)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
