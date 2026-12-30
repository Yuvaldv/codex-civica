#!/usr/bin/env python3
"""Treaties since 2023 from recht.bund.de -> treaties/germany. Every issue is one PDF with one text. Needs pdfplumber and pdftotext.

  python pipeline/germany/fetch_bgbl_index.py                     first: the titles
  python pipeline/germany/recent_treaties.py --list               the issues that hold a treaty, for fetch_bgbl.py
  python pipeline/germany/recent_treaties.py [--id bgbl2-2024-469] [--dry-run]

The rules are those of treaties.py: which titles are treaties, only the German wording, and every letter compared.
"""
from __future__ import annotations

import argparse
import datetime
import json
import re
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "pipeline"))

from common.frontmatter import render_frontmatter  # noqa: E402
from germany.gazette_pdf import Line, Reader  # noqa: E402
from germany.orders import MONTHS, pdf_text, unsealed  # noqa: E402
from germany.treaties import FRAME, OUT, compared, find, kind_of, page_of, subject  # noqa: E402

RAW = ROOT / "data/raw/germany/bgbl"
DAY = r"(\d{1,2})\. (" + "|".join(MONTHS) + r") (\d{4})"


def entries() -> dict[str, str]:
    """"2024/469" -> title, of the issues that hold a treaty."""
    titles = json.loads((RAW / "teil2.json").read_text(encoding="utf-8"))["titles"]
    return {n: t for n, t in titles.items() if kind_of(t)}


def name(number: str) -> str:
    return "bgbl2-" + number.replace("/", "-")


def file(number: str) -> Path:
    return RAW / f"bgbl_2_{number.replace('/', '_')}.pdf"


def iso(m: re.Match) -> str:
    return f"{m[3]}-{MONTHS.index(m[2]) + 1:02}-{int(m[1]):02}"


def convert(job: tuple[str, str]) -> tuple[str, str, dict, list[str]]:
    number, title = job
    path = file(number)
    reader = Reader(str(path), frame=FRAME, columns=True)
    if reader.scanned:
        return number, "", {}, ["a scan"]
    raw = unsealed(pdf_text(path, "-raw"))
    first = " ".join(pdf_text(path, "-raw", "-l", "1").split())
    year, issue = number.split("/")
    out = re.search(rf"Ausgegeben zu Bonn am {DAY}", first)
    day = re.search(rf"\bVom {DAY}", first)
    errors = [] if out and re.search(rf"\bNr\. {issue}\b", first) and year in first else ["the first page names another issue"]
    if not day:
        errors.append("no day of the notice")
    begin = find(reader.items, title)
    if begin is None:
        return number, "", {}, [*errors, "the title was not found"]
    errors += compared(reader, raw)
    if begin:
        errors.append(f"{begin} lines before the title")
    # Who publishes the gazette stands where the notice or law ends, before the treaty; it is not part of the text.
    imprint = [i for i, x in enumerate(reader.items) if isinstance(x, Line) and re.fullmatch(r"Herausgeber: Bundesministerium der Justiz( und für Verbraucherschutz)?", x.text.strip())]
    for i in reversed(imprint):
        if i + 1 < len(reader.items) and isinstance(reader.items[i + 1], Line):
            reader.items[i + 1].fresh = True
        del reader.items[i]
    if len(imprint) != 1:
        errors.append(f"{len(imprint)} lines with the publisher")
    body, facts, more = page_of(reader, name(number), title, raw)
    if out and day:
        facts |= {"published_on": iso(out), "publication_date": iso(day)}
    return number, body, facts, errors + more


def safe(job: tuple[str, str]) -> tuple[str, str, dict, list[str]]:
    try:
        return convert(job)
    except Exception as error:  # noqa: BLE001 - every issue that fails is reported
        return job[0], "", {}, [repr(error)[:300]]


def write(number: str, title: str, body: str, facts: dict) -> None:
    year, issue = number.split("/")
    fields = {
        "title": title, "kind": kind_of(title), "category": subject(title),
        "publication_date": facts["publication_date"], "published_on": facts["published_on"],
        "published_in": [f"BGBl. {year} II Nr. {issue}"], "other_languages": facts["foreign"],
        "pictures_left_out": facts["pictures"] or None, "text_version": "as_enacted", "source_name": "Bundesgesetzblatt Teil II",
        "source_url": f"https://www.recht.bund.de/bgbl/2/{number}/VO.html",
        "source_retrieved_at": datetime.date.fromtimestamp(file(number).stat().st_mtime).isoformat(),
        "generated_by": "pipeline/germany/recent_treaties.py",
    }
    head = render_frontmatter([f"{k}: {json.dumps(v, ensure_ascii=False)}" for k, v in fields.items() if v not in (None, "", [])])
    (OUT / f"{name(number)}.md").write_text(f"{head}# {title}\n\n{body}", encoding="utf-8", newline="\n")


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--id", action="append")
    parser.add_argument("--list", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    wanted = {n: t for n, t in entries().items() if not args.id or name(n) in args.id}
    if args.list:
        print(*(f"2/{n}" for n in wanted))
        return 0
    ready = {n: t for n, t in wanted.items() if file(n).exists()}
    with ProcessPoolExecutor(args.workers) as pool:
        results = list(pool.map(safe, ready.items(), chunksize=2))
    failed = {n: e for n, _, _, e in results if e}
    if not args.dry_run:
        report = RAW / "failed.json"
        known = json.loads(report.read_text(encoding="utf-8")) if report.exists() else {}
        known = {n: e for n, e in known.items() if n not in ready} | failed
        report.write_text(json.dumps(known, ensure_ascii=False, indent=1), encoding="utf-8")
        for number, body, facts, errors in results:
            if errors:
                (OUT / f"{name(number)}.md").unlink(missing_ok=True)
            else:
                write(number, ready[number], body, facts)
    print(f"{len(results) - len(failed)} of {len(ready)} passed ({len(wanted) - len(ready)} not downloaded)")
    print(Counter(re.sub(r"[\d“”].*|\{.*", "", x)[:50] for e in failed.values() for x in e))
    for n, e in failed.items():
        print("FAIL", n, ready[n][:70], "|", "; ".join(e)[:300])
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
