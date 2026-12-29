#!/usr/bin/env python3
"""Orders that extend collective agreements (Allgemeinverbindlicherklärungen): notices of the Bundesanzeiger -> Markdown.

  python pipeline/germany/fetch_gazette.py --orders      first: the ministry's list and the notices that it names
  python pipeline/germany/orders.py [--dry-run] [--id "BAnz AT 30.12.2024 B3"]

Needs pdfplumber and pdftotext. Which agreements are extended today says the list of the Federal Ministry of Labour
(Verzeichnis der für allgemeinverbindlich erklärten Tarifverträge). Notices from before 2012 are not online.
"""
from __future__ import annotations

import argparse
import datetime
import json
import re
import subprocess
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "pipeline"))

from common.frontmatter import render_frontmatter  # noqa: E402
from common.law_markdown import render_body  # noqa: E402
from common.law_model import Law, Node, Source, flatten  # noqa: E402
from germany import check  # noqa: E402
from germany.fetch_gazette import NUMBER, RAW  # noqa: E402
from germany.gazette_pdf import FRAME, Reader, wrap  # noqa: E402

OUT = ROOT / "extension-orders/germany"
MONTHS = "Januar Februar März April Mai Juni Juli August September Oktober November Dezember".split()


def pdf_text(path: Path, *options: str) -> str:
    run = subprocess.run(["pdftotext", "-enc", "UTF-8", *options, str(path), "-"], capture_output=True, check=True)
    return run.stdout.decode("utf-8", "replace")


# Wrong numbers in the list of the ministry: the notice under the number is about something else, and this one fits in title and day.
CORRECTED = {"BAnz AT 04.10.2023 B1": "BAnz AT 04.10.2023 B11"}


def the_list() -> tuple[dict[str, str], str]:
    """Number of a notice -> its branch of the economy, and the day of the list."""
    text = pdf_text(RAW / "orders/list.pdf", "-layout")
    day = re.search(r"Stand:?\s+(\d{1,2}\. \w+ \d{4})", text)[1]
    start = text.index("III. Allgemeinverbindlich erklärte Tarifverträge nach Wirtschaftszweigen", text.index("II. Statistische"))
    branch, out = "", {}
    for m in re.finditer(r"^\f?[a-z]{1,2}\. ([A-ZÄÖÜ].*)$|" + NUMBER.pattern, text[start:], re.M):
        if m[1]:
            branch = " ".join(re.split(r"\s{3,}|\sBezeichnung des Tarifvertrags", m[1])[0].split())
        else:
            number = f"BAnz AT {m[2]} {m[4]}"
            out.setdefault(CORRECTED.get(number, number), branch)
    return out, day


def letters(text: str) -> Counter:
    """What is printed, without white space and without hyphens (words divided at the end of a line are joined)."""
    return Counter(re.sub(r"[\s\-\u00ad\u2010\u2011]", "", text))


def unsealed(text: str) -> str:
    """The electronic seal prints a sentence into the margin; it is not part of the page."""
    return re.sub(r"Die PDF-Datei der amtlichen Veröffentlichung ist mit eine[^\f]*?Hinweis auf Infoseite\.", "", text)


def differences(path: Path, reader: Reader, body: str) -> list[str]:
    """The letters of the page against a second reading of the PDF by another program."""
    printed = letters(unsealed(pdf_text(path, "-raw")))
    ours = letters("".join(check.page_words(body)) + "".join(reader.dropped))
    lost, more = printed - ours, ours - printed
    return [f"letters lost {dict(lost.most_common(8))}, added {dict(more.most_common(8))}"] if lost or more else []


def convert(number: str) -> tuple[str, str, dict, list[str]]:
    path = RAW / "gazette" / f"{number}.pdf"
    reader = Reader(str(path))
    nodes = wrap(reader.nodes())
    body = render_body(Law(number, "germany", "de", "", "as_enacted", Source("", "", "", "", "", ""), body=nodes), {}, lambda run: None)
    body = body.split("\n", 1)[1].lstrip("\n")
    first = pdf_text(path, "-l", "1", "-raw")
    day = re.search(r"^Vom (\d{1,2})\. (\w+) (\d{4})", first, re.M)
    facts = {
        "date": f"{day[3]}-{MONTHS.index(day[2]) + 1:02}-{int(day[1]):02}" if day and day[2] in MONTHS else None,
        "pictures": reader.pictures, "tables": sum(n.kind == "table" for n in _all(nodes)),
        "headings": sum(n.kind == "heading" for n in nodes),
        "issuer": issuer_of(nodes),
    }
    return number, body, facts, differences(path, reader, body) + reader.notes


def issuer_of(nodes: list[Node]) -> str | None:
    """The authority: what stands above the word "Bekanntmachung" on the first page."""
    before = []
    for node in nodes[:3]:
        for part in ([node.title] if node.title else []) + [c.runs for c in node.children if c.kind == "paragraph"]:
            text = " ".join(flatten(part).split())
            if text.startswith("Bekanntmachung"):
                return " ".join(before) or None
            before.append(text)
    return None


def _all(nodes: list[Node]):
    for n in nodes:
        yield n
        yield from _all(n.children)


def name_of(number: str) -> str:
    d, m, y, part = re.match(r"BAnz AT (\d\d)\.(\d\d)\.(\d{4}) (\w+)", number).groups()
    return f"banz-at-{y}-{m}-{d}-{part.lower()}"


def safe(number: str):
    try:
        return convert(number)
    except Exception as error:  # noqa: BLE001 - every notice that fails is reported
        return number, "", {}, [repr(error)]


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--id", action="append")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    branches, day = the_list()
    known = json.loads((RAW / "gazette/index.json").read_text(encoding="utf-8"))
    wanted = [n for n in branches if not args.id or n in args.id]
    missing = [n for n in wanted if "url" not in known.get(n, {})]
    with ProcessPoolExecutor(6) as pool:
        results = list(pool.map(safe, [n for n in wanted if n not in missing]))
    failed = {n: e for n, _, _, e in results if e} | {n: ["not downloaded: " + known.get(n, {}).get("error", "")] for n in missing}
    failed |= {n: ["the notice is about something else: " + known[n]["title"][:90]] for n in wanted
               if n not in failed and not re.search(r"[Aa]llgemeinverbindlich", known[n]["title"])}
    results = [r for r in results if r[0] not in failed]
    for number, errors in failed.items():
        print(f"FAIL  {number}: {'; '.join(errors)[:300]}")
    for number, body, facts, errors in results:
        if errors or args.dry_run:
            continue
        title = known[number]["title"]
        fields = {
            "title": title, "kind": next((k for k in ("Außerkrafttreten", "Änderung") if re.search(rf"über (?:das|die) {k} ", title)), "Allgemeinverbindlicherklärung"), "issuer": facts["issuer"], "category": branches[number],
            "publication_date": facts["date"], "published_in": [number], "listed_on": day, "pictures_left_out": facts["pictures"] or None,
            "text_version": "as_enacted", "source_name": "Bundesanzeiger (Amtlicher Teil)",
            "source_url": known[number]["url"],
            "source_retrieved_at": datetime.date.fromtimestamp((RAW / "gazette" / f"{number}.pdf").stat().st_mtime).isoformat(),
            "generated_by": "pipeline/germany/orders.py",
        }
        OUT.mkdir(parents=True, exist_ok=True)
        head = render_frontmatter([f"{k}: {json.dumps(v, ensure_ascii=False)}" for k, v in fields.items() if v not in (None, "")])
        (OUT / f"{name_of(number)}.md").write_text(f"{head}# {title}\n\n{body}", encoding="utf-8", newline="\n")
    good = [f for _, _, f, e in results if not e]
    print(f"{len(good)} of {len(wanted)} passed; list of {day}; {sum(f['tables'] for f in good)} tables, {sum(f['pictures'] for f in good)} pictures left out; "
          f"no date: {sum(not f['date'] for f in good)}, no issuer: {sum(not f['issuer'] for f in good)}")
    print(Counter(branches[n] for n in wanted))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
