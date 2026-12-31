"""Keeps every version of the source pages of the laws amended since 2006: data/raw/israel/history/pages/<law>.xml.xz (not committed).

The source hands out the whole history of a page in one answer (Special:Export). A law has two pages: the source text ("מקור:"),
and the page that readers see, on which some laws were written before 2014; the second goes to <law>.reader.xml.xz, until 2014.

  python pipeline/israel/history_fetch.py [law ...]      no law: all that were amended
  python pipeline/israel/history_fetch.py regulations [id ...]      the same for regulations, in history/regulations/pages"""
from __future__ import annotations

import http.client
import json
import lzma
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from israel import convert  # noqa: E402
from israel import openlaw_parser as openlaw  # noqa: E402
from israel.history import RAW  # noqa: E402
from israel.knesset import hebrew_year  # noqa: E402
from israel.web import USER_AGENT  # noqa: E402
from israel.wikisource import SOURCE_NS  # noqa: E402

PAGES = RAW / "pages"
FLOOR = "2006-07-20"  # the first day that the site shows
URL = "https://he.wikisource.org/w/index.php?title=Special:Export"
PAUSE = 3
_FILTERS = [{"id": lzma.FILTER_LZMA2, "preset": 1, "dict_size": 1 << 26}]
_STAMP = re.compile(rb"<timestamp>([^<]+)</timestamp>")


def years(raw: dict) -> list[int]:
    """The Hebrew years of its amendments that may be after the first day."""
    out, last = [], 0
    for a in openlaw.parse_history(openlaw.split_page(raw["page"]["content"]).history):
        last = hebrew_year(a.citation) or last
        out.append(last)
    return [y for y in out if y >= 5766]


def amended_since(raw: dict, regulation: bool) -> list[int]:
    """The years of the amendments. The first entry of a regulation is the regulation itself."""
    since = years(raw)
    return since[1:] if regulation and len(since) == len(openlaw.parse_history(openlaw.split_page(raw["page"]["content"]).history)) else since


def _export(title: str, offset: str, until: str | None) -> tuple[bytes, bool]:
    """Up to 1000 versions, and whether there may be more, after the day `offset`; stops reading once a version is later than `until`."""
    limit = 1000
    for attempt in range(1, 12):
        form = urllib.parse.urlencode({"pages": title, "offset": offset, "limit": limit, "dir": "asc", "action": "submit"}).encode()
        try:
            with urllib.request.urlopen(urllib.request.Request(URL, data=form, headers={"User-Agent": USER_AGENT}), timeout=90) as r:
                out = bytearray()
                while chunk := r.read(1 << 20):
                    out += chunk
                    if until and any(t.decode() > until for t in _STAMP.findall(chunk)):
                        break
                return bytes(out), len(_STAMP.findall(out)) >= limit
        except urllib.error.HTTPError as e:
            if e.code not in (429, 500, 502, 503, 504):
                raise
            wait = max(int(e.headers.get("Retry-After") or 0), min(5 * attempt, 40))
        except http.client.HTTPException:  # the answer was cut in the middle: a smaller one
            limit = max(limit // 3, 10)
            wait = 5 * attempt
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            wait = 5 * attempt
        time.sleep(wait)
    raise RuntimeError(f"no answer for {title}")


def keep(title: str, path: Path, until: str | None = None) -> str | None:
    """Writes all versions, and returns the day of the first."""
    parts, offset, first = [], "1", None
    while True:
        text, more = _export(title, offset, until)
        time.sleep(PAUSE)
        stamps = [t.decode() for t in _STAMP.findall(text)]
        parts.append(text)
        first = first or (stamps[0] if stamps else None)
        if not more or until and stamps[-1] > until:
            break
        offset = stamps[-1]
    partial = path.with_suffix(".partial")
    partial.write_bytes(lzma.compress(b"\n".join(parts), filters=_FILTERS))
    partial.replace(path)
    return first


def main() -> None:
    args, cache, pages = sys.argv[1:], convert.CACHE_DIR, PAGES
    if args[:1] == ["regulations"]:
        args, cache, pages = args[1:], RAW.parent / "regulations", RAW / "regulations" / "pages"
    pages.mkdir(parents=True, exist_ok=True)
    laws = args or [p.stem for p in sorted(cache.glob("[0-9]*.json"))]
    todo = []
    for law in laws:
        raw = json.loads((cache / f"{law}.json").read_text(encoding="utf-8"))
        try:
            since = amended_since(raw, cache != convert.CACHE_DIR)
        except openlaw.Unsupported as e:
            print(law, "not read:", e, flush=True)
            continue
        register = raw.get("register") if cache == convert.CACHE_DIR else None
        if (since or any(r["date"] >= FLOOR for r in register or [])) and not (pages / f"{law}.done").exists():
            todo.append((law, raw["page"]["title"], since))
    print(len(todo), "laws", flush=True)
    for n, (law, title, since) in enumerate(todo, 1):
        try:
            first = keep(SOURCE_NS + title, pages / f"{law}.xml.xz")
            if not first or any(y <= 3761 + int(first[:4]) for y in since) and first > FLOOR:
                keep(title, pages / f"{law}.reader.xml.xz", "2015")
            (pages / f"{law}.done").write_text(first or "")
        except (RuntimeError, OSError) as e:
            print(law, e, flush=True)
        if n % 10 == 0:
            print(n, law, first, flush=True)


if __name__ == "__main__":
    main()
