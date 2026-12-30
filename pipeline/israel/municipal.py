#!/usr/bin/env python3
"""Municipal bylaws (חוקי עזר) -> municipal/israel/<ministry document id>.md

    python pipeline/israel/municipal.py --fetch     # download, then convert
    python pipeline/israel/municipal.py             # convert what was downloaded

The texts are the Interior Ministry's ("מבט פנים לרשויות"). That site answers only
from Israel, so they are read from the public archive that keeps copies of it, over.org.il.
Bylaws the ministry lists as repealed are left out. Stdlib only.
"""
from __future__ import annotations

import argparse
import difflib
import io
import json
import logging
import re
import sys
import urllib.parse
import urllib.request
import zipfile
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from common.frontmatter import quote, render_frontmatter  # noqa: E402
from common.law_markdown import render_body  # noqa: E402
from common.law_model import Law, Source  # noqa: E402
from israel import gazette, remarks  # noqa: E402
from israel.docx_bylaw import parse, verify  # noqa: E402
from israel.openlaw_parser import Unsupported  # noqa: E402
from israel.web import USER_AGENT, get_json  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
PAGES_DIR = ROOT / "municipal" / "israel"
FROM_GAZETTE = json.loads((ROOT / "data" / "missing" / "municipal.json").read_text(encoding="utf-8"))  # see municipal_gazette.py
ANOTHER = "the file holds another bylaw"
BY_NAME = json.loads((ROOT / "data" / "missing" / "municipal-names.json").read_text(encoding="utf-8"))
# Files that were read and are the listed bylaw, though the list gives them another name: {number: title, "" for the file's own}.
NAMES = BY_NAME["names"]
MISFILED = BY_NAME["misfiled"]  # {number: its true subject}
FILED = BY_NAME["filed"]  # {number: its true authority}: the list gives a bylaw of one town under another
CACHE_DIR = ROOT / "data" / "raw" / "israel" / "municipal"
TEXTS = ROOT / "data" / "missing" / "municipal-texts"  # typed from an official page, see municipal_gazette.py
BY_HAND = ROOT / "data" / "missing" / "bylaws"  # files that the archive lacks, downloaded from the ministry's site
ARCHIVE = "https://www.over.org.il/api"
MINISTRY = "https://mabat-pnim.moin.gov.il/results/DocumentSearch/2/3#/subject/"
SUBJECTS = "מבט פנים לרשויות — חוקי עזר: "
AUTHORITIES = "מבט פנים לרשויות — מידע כללי: גופים מוניציפליים"
LABELS = {"amended": "תיקונים", "signatures": "חתומים", "history": "פרסומים ותיקונים", "asides": remarks.HEADING}
_REPEALED = re.compile(r"בוטל|החוק בחש")


def _key(row: dict) -> tuple[str, str]:
    """A bylaw is often listed twice, and only the later row says that it was repealed. Names differ in small ways:
    "חוק עוד", "תשכב" for "התשכ"ב"."""
    name = re.split(r"\W*ה?חוק בחש|\W*ה?חוק בוטל|בוטל", row["שם חוק"])[0]
    return row["גוף מוניציפלי"], re.sub(r"ה?(תש[א-ת]{1,2})$", r"\1", re.sub(r"^חו[קר]ע(?:זר|וד)", "", _letters(name)))


def repeals(rows: list[dict]) -> dict[tuple[str, str], dict]:
    """The rows that say a bylaw was repealed, by the key of the bylaw; the last one of each."""
    return {_key(r): r for r in sorted(rows, key=lambda r: r["תאריך עדכון"]) if _REPEALED.search(r["שם חוק"])}


def _day(text: str) -> date | None:
    m = re.search(r"(\d{1,2})[./-](\d{1,2})[./-](\d{4})", text)
    try:
        return date(int(m[3]), int(m[2]), int(m[1])) if m else None
    except ValueError:
        return None


def repeal_note(row: dict, repeal: dict | None, law: Law) -> str | None:
    """How the bylaw was repealed, as the ministry's list says; None if it does not, or if it contradicts itself:
    some notes name a booklet that only amended the bylaw."""
    if not repeal or repeal["תאריך עדכון"] < row["תאריך עדכון"]:
        return None
    text = repeal["שם חוק"]
    text = re.sub(r"\s+", " ", text[_REPEALED.search(text).start():])
    day = _day(text)
    if day and any((d := _day(a.citation)) and d > day for a in law.history):
        return None
    if m := re.search(r"(?:על[ -]ידי|ע\"י|באמצעות) (חוק עזר [^)(]*[)(][^)]*\)(?:, ה?תש\S+ ?-? ?\d{4})?)", text):
        by = re.sub(r" ?- ?(\d{4})$", r"-\1", m[1].replace(" )", " ("))
        return f"הוא בוטל על ידי {by}."
    where = re.search(r"(חש\"[מם]|ק\"ת) *(\d+)\D{1,3}ב?עמוד *(\d+)", text)
    if not where:
        return ""
    gazette = 'חש"ם' if where[1].startswith("חש") else 'ק"ת'
    return f"הביטול פורסם ב{gazette} {where[2]}, עמ' {where[3]}" + (f" ({day.day}.{day.month}.{day.year})." if day else ".")


def _rows(dataset: str) -> list[dict]:
    rows: list[dict] = []
    while True:
        page = get_json(f"{ARCHIVE}/append/{dataset}/rows", {"limit": 500, "offset": len(rows), "latest": "true"})["rows"]
        rows += page
        if len(page) < 500:
            return rows


def row_of(number: str) -> tuple[dict, dict]:
    """The ministry's row of a bylaw, and that of its authority."""
    rows, bodies = (json.loads((CACHE_DIR / f"{n}.json").read_text(encoding="utf-8")) for n in ("bylaws", "authorities"))
    row = next(r for r in rows if r["מזהה מסמך"] == number)
    return row, next(a for a in bodies if a["גוף מוניציפלי"] == row["גוף מוניציפלי"] and a["קוד סוג ארגון"] == "4")


def list_datasets() -> dict[str, str]:
    """Title -> id of the archive's lists of the ministry's database. Kept in datasets.json."""
    datasets: dict[str, str] = {}
    page = 1
    while True:
        found = get_json(f"{ARCHIVE}/home/datasets", {"q": "מבט פנים", "page": page})
        datasets.update({d["title"]: d["id"] for d in found["items"]})
        if page * found["page_size"] >= found["total"]:
            break
        page += 1
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    (CACHE_DIR / "datasets.json").write_text(json.dumps(datasets, ensure_ascii=False), encoding="utf-8")
    return datasets


def fetch() -> None:
    datasets = list_datasets()
    rows = []
    for title, dataset in sorted(datasets.items()):
        if not title.startswith(SUBJECTS):
            continue
        logging.info("downloading %s", title)
        rows += _rows(dataset)
        latest = max(get_json(f"{ARCHIVE}/datasets/{dataset}/versions"), key=lambda v: v["version_number"])
        request = urllib.request.Request(f"{ARCHIVE}/versions/{latest['id']}/download.zip", headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(request, timeout=300) as response:
            _unpack(zipfile.ZipFile(io.BytesIO(response.read())))
    (CACHE_DIR / "bylaws.json").write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
    (CACHE_DIR / "authorities.json").write_text(
        json.dumps(_rows(datasets[AUTHORITIES]), ensure_ascii=False), encoding="utf-8")


def _unpack(archive: zipfile.ZipFile) -> None:
    for item in archive.infolist():
        if item.filename.endswith(".zip"):
            _unpack(zipfile.ZipFile(io.BytesIO(archive.read(item))))
        elif m := re.match(r"(\d+) - .*\.docx$", item.filename.rsplit("/", 1)[-1]):
            (CACHE_DIR / f"{m[1]}.docx").write_bytes(archive.read(item))


def _letters(text: str) -> str:
    return re.sub(r"[^א-ת]", "", text)


def _alike(a: str, b: str) -> float:
    return difflib.SequenceMatcher(None, _letters(a), _letters(b)).ratio()


def same_bylaw(listed: str, title: str, authority: str) -> bool:
    """A few files hold another bylaw than the one listed: other town, or other subject."""
    if "אימוץ" in listed and "אימוץ" not in title:  # a town adopting the ministry's model bylaw
        return _letters(authority) in _letters(title)
    if _alike(listed, title) < 0.75 and _letters(title) not in _letters(listed):
        return False
    towns = [re.search(r"^חוק עזר ל([^(]*[א-ת]) *\(", t) for t in (listed, title)]
    if all(towns) and _alike(towns[0][1], towns[1][1]) < 0.7 and _letters(authority) not in _letters(title) and _letters(towns[1][1]) not in _letters(listed):
        return False
    for part in (r"^[^(]*", r"\(([^)]*)\)"):
        a, b = re.search(part, listed), re.search(part, title)
        if a and b and _alike(a[0], b[0]) < 0.6:
            return False
    return True


def published(law: Law) -> str | None:
    """The day of first publication, from the file's own line "פורסם: …(1.5.1958)…"."""
    for a in law.history:
        if a.citation.startswith("פורסם") and (m := re.search(r"\((\d{1,2})\.(\d{1,2})\.(\d{4})\)", a.citation)):
            try:
                return date(int(m[3]), int(m[2]), int(m[1])).isoformat()
            except ValueError:
                return None
    return None


def frontmatter(law: Law, row: dict, authority: dict, note: str | None = None) -> str:
    lines = [f"title: {quote(law.title)}", "hide_table_of_contents: true",
             f"authority: {quote(row['גוף מוניציפלי'])}", f"authority_type: {quote(authority['סוג גוף'])}",
             f"district: {quote(authority['מחוז'])}", f"subject: {quote(row['נושא'])}"]
    if day := published(law):
        lines.append(f"publication_date: {day}")
    if "הוראת שעה" in law.title:
        lines.append("temporary: true")
    if note is not None:
        lines += ["repealed: true"] + [f"repealed_note: {quote(note)}"] * bool(note)
    lines += [f"source_name: {quote(law.source.name)}", f"source_url: {quote(law.source.url)}",
              f"source_revised_at: {quote(law.source.revised_at)}", "generated_by: pipeline/israel/municipal.py"]
    return render_frontmatter(lines)


def listed() -> list[dict]:
    rows = json.loads((CACHE_DIR / "bylaws.json").read_text(encoding="utf-8"))
    return [{**r, "גוף מוניציפלי": FILED.get(r["מזהה מסמך"], r["גוף מוניציפלי"])} for r in rows]


def newest(pages: dict[str, str], rows: list[dict]) -> dict[str, str]:
    """The ministry lists some bylaws twice, one of them often an older text: keep the last updated."""
    kept: dict[tuple[str, str], str] = {}
    for row in sorted(rows, key=lambda r: (r["תאריך עדכון"], int(r["מזהה מסמך"]))):
        if page := pages.get(row["מזהה מסמך"]):
            kept[row["גוף מוניציפלי"], _letters(page.split("\n", 2)[1])] = row["מזהה מסמך"]
    return {i: pages[i] for i in kept.values()}


def convert_one(job: tuple) -> tuple[str, str, str]:
    """(id, page, reason there is none). A job is a row, its authority and the row that says it was repealed."""
    row, authority, repeal = job
    doc_id = row["מזהה מסמך"]
    path = CACHE_DIR / f"{doc_id}.docx"
    if not path.exists():
        path = BY_HAND / path.name
    if not path.exists():
        return doc_id, "", "no .docx file in the archive"
    source = Source("משרד הפנים, מבט פנים לרשויות", MINISTRY + row["מזהה נושא"], doc_id, row["תאריך עדכון"], "", "")
    try:
        law, raw = parse(path, doc_id, source)
    except Unsupported as e:
        return doc_id, "", f"unsupported: {str(e).splitlines()[0]}"
    if doc_id not in NAMES and not same_bylaw(row["שם חוק"], law.title, row["גוף מוניציפלי"]):
        return doc_id, "", f"{ANOTHER}: {law.title}"
    if any(a.citation.startswith("בוטל") for a in law.history):
        return doc_id, "", "repealed"
    body = render_body(law, LABELS, lambda run: None)
    if errors := verify(raw, body):
        return doc_id, "", "; ".join(errors)
    # As checked, but with the editor's remarks on the wording at the end.
    law.title, printed = NAMES.get(doc_id) or law.title, law.title
    body = render_body(law, LABELS, lambda run: None, aside=remarks.is_remark)
    if printed.startswith("צבא"):  # the order at the head of the notices of Judea and Samaria
        body = body.replace("\n\n", f"\n\n- {printed}\n\n", 1)
    if also := re.search(r"\((תקף גם ב[^()]+)\)", row["שם חוק"]):
        body = body.rstrip() + f"\n\n- <small>ברשימת משרד הפנים: {also[1]}.</small>\n"
    if doc_id in MISFILED:  # another bylaw of the town, which the list lacks, under a wrong name
        body = body.rstrip() + f"\n\n- <small>במאגר משרד הפנים הקובץ רשום בשם אחר: {' '.join(row['שם חוק'].split())}.</small>\n"
        row = {**row, "נושא": MISFILED[doc_id]}
    return doc_id, frontmatter(law, row, authority, repeal_note(row, repeal, law)) + gazette.link_citations(body, LABELS["history"]), ""


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--fetch", action="store_true", help="download first (about 120 MB)")
    parser.add_argument("--dry-run", action="store_true", help="convert and check, write nothing")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    if args.fetch:
        fetch()
    rows = listed()
    bodies = json.loads((CACHE_DIR / "authorities.json").read_text(encoding="utf-8"))
    authorities = {a["גוף מוניציפלי"]: a for a in bodies if a["קוד סוג ארגון"] == "4"}  # not companies
    over = repeals(rows)
    jobs = [(r, authorities[r["גוף מוניציפלי"]], over.get(_key(r))) for r in rows if not _REPEALED.search(r["שם חוק"])]
    with ProcessPoolExecutor() as pool:
        results = list(pool.map(convert_one, jobs, chunksize=50))
    pages = newest({i: page for i, page, _ in results if page}, rows)
    if not args.dry_run:
        PAGES_DIR.mkdir(parents=True, exist_ok=True)
        for i, page in pages.items():
            (PAGES_DIR / f"{i}.md").write_text(page, encoding="utf-8")
        for old in PAGES_DIR.glob("[0-9]*.md"):  # repealed since, or no longer convertible
            if old.stem not in pages and "-" not in old.stem and old.stem not in FROM_GAZETTE and not (TEXTS / old.name).exists():
                old.unlink()
    names = {r["מזהה מסמך"]: r["שם חוק"] for r in rows}
    for i, _, reason in results:
        if reason and reason != "repealed":
            print(f"FAIL  {i}  {names[i]}\n        {reason}")
    print(f"{len(rows)} listed, {len(rows) - len(jobs) + sum(r == 'repealed' for *_, r in results)} repealed, "
          f"{sum(bool(page) for _, page, _ in results) - len(pages)} listed twice, {len(pages)} converted, "
          f"{sum(chr(10) + 'repealed: true' in p[:3000] for p in pages.values())} of them marked repealed; not converted:",
          dict(Counter(re.split(r"[:<]", r)[0] for *_, r in results if r and r != "repealed")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
