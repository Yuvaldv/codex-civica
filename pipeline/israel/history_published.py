"""The day of publication of booklets that the register doesn't settle, read from the footer of their pages:
"ספר החוקים 2516, י"ח בכסלו התשע"ו, 30.11.2015" → data/history/published.json {url: day}. Run after history_effect.py, and run that again."""
from __future__ import annotations

import datetime as dt
import json
import re
import subprocess
import sys
import tempfile
import time
import urllib.request
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "pipeline"))
from israel.history import RAW  # noqa: E402
from israel.history_effect import MONTHS  # noqa: E402
from israel.web import USER_AGENT  # noqa: E402

FILE = ROOT / "data" / "history" / "published.json"


def footer_day(text: str) -> str | None:
    """The date that stands near the name of the series on most of the pages."""
    text = re.sub("[\u200e\u200f\u202a-\u202e\u2066-\u2069]", "", text)
    top = re.findall(rf"(\d{{1,2}})\s*ב?({'|'.join(MONTHS)})\s*(\d{{4}})", "\n".join([x for x in text.split("\n") if x.strip()][:7]))
    if len(top) == 1:  # the front page
        return dt.date(int(top[0][2]), MONTHS[top[0][1]], int(top[0][0])).isoformat()
    found: Counter = Counter()
    for page in text.split("\f"):
        for line in page.split("\n"):
            if re.search(r"ספר\s*החוקים|םיקוחה\s*רפס", line):
                for a, b, c in re.findall(r"(?<!\d)(\d{1,4})\.(\d{1,2})\.(\d{1,4})(?!\d)", line):
                    d, y = (a, c) if len(c) == 4 else (c, a)
                    try:
                        found[dt.date(int(y), int(b), int(d)).isoformat()] += 1
                    except ValueError:
                        pass
    return found.most_common(1)[0][0] if len(found) == 1 or found and found.most_common(2)[0][1] > 2 * found.most_common(2)[1][1] else None


def main() -> None:
    known = json.loads(FILE.read_text(encoding="utf-8")) if FILE.exists() else {}
    effect = json.loads((RAW / "effect.json").read_text(encoding="utf-8"))
    for url in [u for u, r in effect.items() if not r["published"] and "fs.knesset.gov.il" in u and u not in known]:
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": USER_AGENT}), timeout=60) as r:
                data = r.read()
        except OSError as e:
            print(url, e, flush=True)
            continue
        with tempfile.NamedTemporaryFile(suffix=".pdf") as f:
            f.write(data)
            f.flush()
            text = subprocess.run(["pdftotext", "-layout", f.name, "-"], capture_output=True, timeout=60).stdout.decode("utf-8", "ignore")
        if day := footer_day(text):
            known[url] = day
        else:
            print(url, "no day", flush=True)
        FILE.write_text(json.dumps(known, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8")
        time.sleep(.5)
    print(len(known), "days", flush=True)


if __name__ == "__main__":
    main()
