"""Fetch Open Law Book source pages from Hebrew Wikisource, 50 per request."""
from __future__ import annotations

import re
import time
import urllib.parse

from israel.web import get_json
from israel.openlaw_parser import RawPage

API = "https://he.wikisource.org/w/api.php"
SOURCE_NS = "מקור:"
BATCH = 50


def _query(**params) -> dict:
    return get_json(API, {"action": "query", "format": "json", "formatversion": 2, **params}, post=True)


def _chunks(items: list[str], n: int = BATCH):
    return (items[i:i + n] for i in range(0, len(items), n))


def page_url(title: str) -> str:
    return "https://he.wikisource.org/wiki/" + urllib.parse.quote(title.replace(" ", "_"), safe=":()_-,")


def search_title(title: str) -> str:
    """'חוק X [נוסח משולב], התשכ"ט-1969' -> page name 'חוק X'."""
    t = re.sub(r"\s*\[[^\]]*\]", "", title)
    t = re.sub(r",\s*(?:ה?תש|\d{4}|מס['׳]).*$", "", t)
    return re.sub(r"[־–—]", "-", t).strip(" ,.")


def page_law_id(content: str) -> str | None:
    m = re.search(r"^<מאגר (\d+)", content, re.M)
    return m.group(1) if m else None


def _pages(titles: list[str]) -> list[RawPage]:
    """One API answer can be cut short by size, so follow `continue`."""
    out: dict[str, RawPage] = {}
    cont: dict = {}
    while True:
        data = _query(prop="revisions", rvprop="ids|timestamp|content", rvslots="main",
                      redirects=1, titles="|".join(titles), **cont)
        for p in data.get("query", {}).get("pages", []):
            for r in p.get("revisions", []):
                out[p["title"]] = RawPage(p["title"].removeprefix(SOURCE_NS), r["slots"]["main"]["content"],
                                          str(r["revid"]), r["timestamp"], str(p["pageid"]))
        if "continue" not in data:
            return list(out.values())
        cont = data["continue"]


def fetch_titles(titles: list[str]) -> list[RawPage]:
    return [p for chunk in _chunks(sorted(set(titles))) for p in _pages([SOURCE_NS + t for t in chunk])]


def fetch_sources(wanted: dict[str, str]) -> dict[str, RawPage]:
    """law id -> source page, for {law id: title}. The id inside the page decides, not the title."""
    found: dict[str, RawPage] = {}
    for chunk in _chunks(sorted({search_title(t) for t in wanted.values()})):
        for page in _pages([SOURCE_NS + t for t in chunk]):
            law_id = page_law_id(page.content)
            if law_id in wanted:
                found[law_id] = page
    missing = [i for i in wanted if i not in found]
    titles = []
    for law_id in missing:  # renamed laws: look the id up
        hits = _query(list="search", srnamespace="*", srlimit=5,
                      srsearch=f'insource:"מאגר {int(law_id)}"')["query"]["search"]
        titles += [h["title"] for h in hits if h["title"].startswith(SOURCE_NS)
                   and "/" not in h["title"]]  # subpages hold drafts and variants
    for chunk in _chunks(titles):
        for page in _pages(chunk):
            law_id = page_law_id(page.content)
            if law_id in missing:
                found[law_id] = page
    return found


def existing_pages(titles: set[str]) -> dict[str, str]:
    """title -> URL for those titles that exist as pages."""
    out: dict[str, str] = {}
    for n, chunk in enumerate(_chunks(sorted(titles))):
        time.sleep(bool(n))
        q = _query(titles="|".join(chunk), redirects=1)["query"]
        alias = {t: t for t in chunk}
        for step in ("normalized", "redirects"):
            moves = {m["from"]: m["to"] for m in q.get(step, [])}
            alias = {k: moves.get(v, v) for k, v in alias.items()}
        live = {p["title"] for p in q["pages"] if not p.get("missing") and not p.get("invalid")}
        out.update({t: page_url(final) for t, final in alias.items() if final in live})
    return out
