"""Keeps the text of the gazette booklets that amended regulations (and laws, by order) since 2006, from the Ministry of Justice.

  python pipeline/israel/history_booklets.py      writes data/raw/israel/history/booklets/<file>.json (not committed)

One request at a time, with a pause; what is there isn't asked for again. The files of the Knesset are read by amendments.py."""
from __future__ import annotations

import json
import logging
import sys
import tempfile
import time
import urllib.error
import urllib.request
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from israel import convert, digital  # noqa: E402
from israel import openlaw_parser as openlaw  # noqa: E402
from israel.history import RAW  # noqa: E402
from israel.knesset import hebrew_year  # noqa: E402
from israel.web import USER_AGENT  # noqa: E402

KEPT = RAW / "booklets"
HOST = "https://free-justice.openapi.gov.il/"
PAUSE = 1.5


def path_of(url: str) -> Path:
    return KEPT / (url.rsplit("/", 1)[-1] + ".json")


def wanted() -> list[str]:
    """The files of the amendments since 2006: of regulations first, then of laws; and those of new regulations."""
    out, born = {}, {}
    for folder in (RAW.parent / "regulations", convert.CACHE_DIR):
        for p in sorted(folder.glob("[0-9]*.json")):
            try:
                raw = json.loads(p.read_text(encoding="utf-8"))
                history = openlaw.parse_history(openlaw.split_page(raw["page"]["content"]).history)
            except (openlaw.Unsupported, KeyError):
                continue
            year = 0
            for n, a in enumerate(history):
                year = hebrew_year(a.citation) or year
                if year >= 5766 and (a.url or "").startswith(HOST):
                    if n:
                        out[a.url] = None
                    elif folder.name == "regulations" and not (raw.get("register") or {}).get("published"):
                        born[a.url] = None  # the day on which a regulation was made isn't in the register
    return list(out | born)


def ask(url: str) -> bytes:
    for attempt in range(1, 7):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": USER_AGENT}), timeout=90) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code not in (429, 500, 502, 503, 504) or attempt == 6:
                raise
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            if attempt == 6:
                raise
        time.sleep(20 * attempt)
    raise RuntimeError("no answer")


def read(url: str, data: bytes) -> str:
    """Keeps the paragraphs of a file. Returns what went wrong."""
    logging.disable(logging.ERROR)
    try:
        with tempfile.NamedTemporaryFile(suffix=".pdf") as f:
            f.write(data)
            f.flush()
            blocks = [{k: b.get(k) for k in ("page", "text", "section", "title", "centred")} for b in digital.paragraphs(digital.pages(f.name))]
        partial = path_of(url).with_suffix(".partial")
        partial.write_text(json.dumps(blocks, ensure_ascii=False), encoding="utf-8")
        partial.replace(path_of(url))
    except Exception as e:  # noqa: BLE001  one bad file must not stop the others
        return f"{url[-50:]} {e!r}"[:200]
    return ""


def main() -> None:
    KEPT.mkdir(parents=True, exist_ok=True)
    todo = [u for u in wanted() if not path_of(u).exists()]
    print(len(todo), "files", flush=True)
    waiting: list = []
    with ProcessPoolExecutor(3) as pool:
        for n, url in enumerate(todo, 1):
            try:
                waiting.append(pool.submit(read, url, ask(url)))
            except Exception as e:  # noqa: BLE001
                print(url[-50:], repr(e)[:150], flush=True)
            time.sleep(PAUSE)
            while len(waiting) > 6 or waiting and (waiting[0].done() or n == len(todo)):
                if wrong := waiting.pop(0).result():
                    print(wrong, flush=True)
            if n % 200 == 0:
                print(n, flush=True)


if __name__ == "__main__":
    main()
