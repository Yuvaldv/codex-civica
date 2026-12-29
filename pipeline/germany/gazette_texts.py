#!/usr/bin/env python3
"""The text of laws and regulations of which "Gesetze im Internet" has only the heading, from the gazette that published them.

  python pipeline/germany/convert.py --all          first: it writes the pages, without these texts
  python pipeline/germany/gazette_texts.py [--dry-run] [--id luftvodv_260]

The text goes into the page that exists. It is the text of the day it was published, and the page says so: wording_from,
wording_source_name and wording_source_url in its front matter. Needs pdfplumber and pdftotext.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "pipeline"))

from common.law_markdown import render_body  # noqa: E402
from common.law_model import Law, Source  # noqa: E402
from germany import check  # noqa: E402
from germany.gazette_pdf import Line, Reader, wrap  # noqa: E402
from germany.orders import letters, pdf_text, unsealed  # noqa: E402
from germany.treaties import _text  # noqa: E402

RAW = ROOT / "data/raw/germany"
NOTES = "\n## Hinweise der Quelle "
FRAME = re.compile(
    r"\d*\s*Bundesgesetzblatt\s*J ?ahrgang\s*\d{4}\s*,?\s*Teil\s*I\b|Seite \d+ von \d+|Bundesgesetzblatt$|Teil I$|\d{4}\s+Ausgegeben zu|Bekanntmachung$|Veröffentlicht am|BAnz AT|www\.bundesanzeiger|Bundesanzeiger"
    r"|(?:L 115/\d+|[\d.]+) DE Amtsblatt der Europäischen Union")
BGBL, BANZ, EU = "Bundesgesetzblatt Teil I", "Bundesanzeiger (Amtlicher Teil)", "Amtsblatt der Europäischen Union"
# id: (pages, the first words of the text, the first words of what follows it). Without an entry: the whole issue.
PART = {
    "orgerl1998": ("bgbl1/bgbl1_1998_73.pdf", 4, 5, "Bekanntmachung des Organisationserlasses", None, "BGBl. 1998 I Nr. 73, S. 3288", BGBL),
    "dba_taipeh": ("bgbl1/bgbl1_2012_46.pdf", 11, 24, "Abkommen zwischen dem Deutschen Institut", "Protokoll zum Abkommen", "BGBl. 2012 I Nr. 46, S. 2081", BGBL),
    "dbaprot_taipeh": ("bgbl1/bgbl1_2012_46.pdf", 11, 24, "Protokoll zum Abkommen", "Verordnung über die Vermutung", "BGBl. 2012 I Nr. 46, S. 2090", BGBL),
    "euv_2022_612": ("eurlex/32022R0612.pdf", 1, None, "Verordnung (EU) 2022/612", None, "ABl. L 115 vom 13.4.2022, S. 1", EU),
}


def squeeze(text: str) -> str:
    return re.sub(r"[^a-zäöüß0-9]", "", text.lower())


def jobs() -> list[tuple]:
    out = []
    orders = json.loads((RAW / "gazette/index.json").read_text(encoding="utf-8"))
    for folder, ident, _, places, title in json.loads((RAW / "missing.json").read_text(encoding="utf-8")):
        if ident in PART:
            file, first, last, begin, end, cited, name = PART[ident]
            url = "https://eur-lex.europa.eu/legal-content/DE/TXT/?uri=CELEX:32022R0612" if name == EU else \
                "https://media.offenegesetze.de/bgbl1/{}/{}#page={}".format(re.search(r"_(\d{4})_", file)[1], file.split("/")[1], first)
            out.append((folder, ident, file, first, last, begin, end, cited, name, url))
            continue
        joined = " ".join(places or [])
        if m := re.search(r"BAnz AT [\d.]+ [VB]\d+", joined):
            file = RAW / "gazette" / f"{m[0]}.pdf"
            if file.exists():
                out.append((folder, ident, f"gazette/{m[0]}.pdf", 1, None, title, None, m[0], BANZ, orders[m[0]]["url"]))
        elif m := re.search(r"BGBl\.? I (20\d\d), Nr\. (\d+)", joined):
            file = RAW / "bgbl" / f"bgbl_1_{m[1]}_{m[2]}.pdf"
            if file.exists():
                out.append((folder, ident, f"bgbl/{file.name}", 1, None, title, None, f"BGBl. {m[1]} I Nr. {m[2]}", BGBL, f"https://www.recht.bund.de/bgbl/1/{m[1]}/{m[2]}/VO.html"))
    return out


def start(items: list, words: str, after: int = 0) -> int | None:
    want = squeeze(words)[:45]
    lines = [squeeze(x.text) if isinstance(x, Line) else "" for x in items]
    for i in range(after, len(items)):
        if lines[i] and "".join(lines[i:i + 5]).startswith(want):
            return i
    return None


def convert(job: tuple) -> tuple[str, str, list[str], int]:
    folder, ident, file, first, last, begin, end, *_ = job
    path = RAW / file
    reader = Reader(str(path), first, last, FRAME, columns=file.startswith("bgbl1/"))
    if reader.scanned:
        return ident, "", ["a scan"], 0
    errors = [n for n in reader.notes if "turned" in n]
    pages = ["-f", str(first), *(["-l", str(last)] if last else [])]
    whole = letters("".join(map(_text, reader.items)) + "".join(reader.dropped))
    printed = letters(unsealed(pdf_text(path, "-raw", *pages)))
    if whole != printed:
        errors.append(f"letters lost {dict((printed - whole).most_common(9))}, added {dict((whole - printed).most_common(9))}")
    at = start(reader.items, begin)
    if at is None and (m := re.match(r"\S+ Durchführungsverordnung", begin)):
        at = start(reader.items, m[0])
    if at is None:
        return ident, "", [*errors, f"the beginning “{begin[:50]}” was not found"], 0
    until = start(reader.items, end, at + 1) if end else None
    if end and until is None:
        return ident, "", [*errors, f"the end “{end[:50]}” was not found"], 0
    reader.items, reader.dropped = reader.items[at:until], []
    before = letters("".join(map(_text, reader.items)))
    if reader.columns:
        reader.only_german()
    body = render_body(Law(ident, "germany", "de", "", "as_enacted", Source("", "", "", "", "", ""), body=wrap(reader.nodes())), {}, lambda run: None).split("\n", 1)[1].lstrip("\n")
    ours = letters("".join(check.page_words(body)) + "".join(reader.dropped))
    if ours != before:
        errors.append(f"page: letters lost {dict((before - ours).most_common(9))}, added {dict((ours - before).most_common(9))}")
    opening = re.match(r"## (.*?) <span[^>]*>\n+", body)
    page_title = json.loads(re.search(r"^title: (.*)$", (ROOT / folder / "germany" / f"{ident}.md").read_text(encoding="utf-8"), re.M)[1])
    if opening and squeeze(re.sub(r"<[^>]*>", "", opening[1])) == squeeze(page_title):
        body = body[opening.end():]  # the title of the page
    return ident, body, errors, reader.pictures


def fill(job: tuple, body: str) -> None:
    folder, ident, _, _, _, _, _, cited, name, url = job
    path = ROOT / folder / "germany" / f"{ident}.md"
    head, page = path.read_text(encoding="utf-8").removeprefix("---\n").split("\n---\n", 1)
    lines = [x for x in head.split("\n") if not re.match(r"missing_text:|wording_\w+:", x)]
    at = next(i for i, x in enumerate(lines) if x.startswith("text_version:"))
    lines[at] = 'text_version: "as_enacted"'
    lines[at + 1:at + 1] = [f"{k}: {json.dumps(v, ensure_ascii=False)}" for k, v in (("wording_from", cited), ("wording_source_name", name), ("wording_source_url", url))]
    title = page.split("\n", 1)[0]
    notes = NOTES + page.split(NOTES, 1)[1] if NOTES in page else ""
    path.write_text("---\n" + "\n".join(lines) + f"\n---\n{title}\n\n{body.rstrip()}\n{notes}", encoding="utf-8", newline="\n")


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--id", action="append")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    todo = [j for j in jobs() if not args.id or j[1] in args.id]
    with ProcessPoolExecutor(5) as pool:
        results = list(pool.map(convert, todo))
    bad = 0
    for job, (ident, body, errors, pictures) in zip(todo, results):
        if errors:
            bad += 1
            print("FAIL", ident, "|", "; ".join(errors)[:400])
        elif not args.dry_run:
            fill(job, body)
        if pictures:
            print("pictures not shown:", ident, pictures)
    print(f"{len(todo) - bad} of {len(todo)} passed", Counter(j[8] for j in todo))
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
