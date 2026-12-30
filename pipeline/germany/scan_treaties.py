#!/usr/bin/env python3
"""The treaties of the Bundesgesetzblatt Teil II before 1999, of which only scans exist, read by Google Vision (scan_pdf.py).

  python pipeline/germany/scan_treaties.py --list
  python pipeline/germany/scan_treaties.py --year 1998 --read        downloads the issues and pays for pages not read yet
  python pipeline/germany/scan_treaties.py --year 1998 [--dry-run]   writes the pages from what was read, costs nothing

Which entries hold a treaty and where they begin and end is decided as in treaties.py, with the same checks.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
import urllib.request
from collections import Counter
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "pipeline"))

from common.law_model import flatten  # noqa: E402
from germany import archive, treaties  # noqa: E402
from germany.fetch_treaties import RAW  # noqa: E402
from germany.gazette_pdf import Line  # noqa: E402
from germany.scan_pdf import KEPT, ScanReader, read_page, vocabulary  # noqa: E402
from germany.scan_texts import gaps  # noqa: E402
from germany.treaties import drop, entries, FIRST_DIGITAL, kind_of, OUT, pages  # noqa: E402

MEDIA = "https://media.offenegesetze.de/bgbl2/"


def file_of(x: dict) -> Path:
    return archive.path_of(x)


def download(x: dict) -> str | None:
    path = file_of(x)
    if path.exists():
        return None
    for wait in (3, 15, None):
        try:
            request = urllib.request.Request(f"{MEDIA}{x['year']}/{path.name}", headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(request, timeout=300) as answer:
                data = answer.read()
            if data.startswith(b"%PDF"):
                path.write_bytes(data)
                return None
            error = "no PDF"
        except OSError as e:
            error = repr(e)[:120]
        if wait:
            time.sleep(wait)
    return error


def span(x: dict, issue: list[dict]) -> range:
    """The pages of an entry: up to the page on which the next one begins."""
    length = pages(file_of(x))
    if any((y["pdf_page"] or 0) > length for y in issue):
        issue = treaties.renumbered(issue, length)
        x = next(y for y in issue if y["id"] == x["id"])
    # Not the next one on the same page: the index does not always have them in the order of the page.
    after = next((y for y in issue if (y["pdf_page"] or 0) > x["pdf_page"]), None)
    return range(max(x["pdf_page"], 1), min(after["pdf_page"] if after else length, length) + 1)


def cut_off(x: dict, issue: list[dict]) -> bool:
    """Of some issues the source has only the first page."""
    return not span(x, issue) or (x["num_pages"] or 1) > 1 and pages(file_of(x)) == 1


def scan(path: Path, first: int, last: int) -> ScanReader:
    numbers = list(range(first, last + 1))
    missing = [n for n in numbers if not (KEPT / f"{path.stem}-p{n:03}.json.gz").exists()]
    if missing:
        raise RuntimeError(f"{len(missing)} pages were not read yet")
    reader = ScanReader(path, numbers)
    reader.numbers = numbers
    return reader


def as_printed(x: dict, issue: list[dict]) -> list[dict]:
    """The entries that begin on the same page as this one, in the order in which they stand there."""
    length = pages(file_of(x))
    issue = treaties.renumbered(issue, length) if any((y["pdf_page"] or 0) > length for y in issue) else issue
    page = next(y for y in issue if y["id"] == x["id"])["pdf_page"]
    items = scan(file_of(x), page, page).items
    here = [y for y in issue if y["pdf_page"] == page]
    at = {y["id"]: treaties.find(items, y["title"]) for y in here}
    if None in at.values() or len(set(at.values())) < len(at):
        return issue
    here.sort(key=lambda y: at[y["id"]])
    return [here.pop(0) if y["pdf_page"] == page else y for y in issue]


def once(x: dict, issue: list[dict]) -> list[dict]:
    """The index has some entries twice. One is enough, if the title stands on that page only once."""
    twins = [y for y in issue if y is not x and y["pdf_page"] == x["pdf_page"] and treaties.plain(y["title"])[:60] == treaties.plain(x["title"])[:60]]
    if not twins or not 0 < x["pdf_page"] <= pages(file_of(x)):
        return issue
    items = scan(file_of(x), x["pdf_page"], x["pdf_page"]).items
    at = treaties.find(items, x["title"])
    return issue if at is None or treaties.find(items, x["title"], at + 1) is not None else [y for y in issue if y not in twins]


def places(reader: ScanReader) -> list[str]:
    """What the page lists as uncertain."""
    out = [f"PDF-Seite {n}: „{word}“ in „{around}“" for n, word, around in reader.doubts(reader.numbers)]
    out += [f"PDF-Seite {x.leaf}: Reihenfolge der Wörter in „{x.text.strip()}“" for x in treaties.lines_apart(reader.items, treaties.plain(reader.raw()))[1]]
    for top in getattr(reader, "tree", []):
        texts = []

        def walk(node) -> None:
            texts.append(flatten(node.runs))
            for c in node.children:
                walk(c)
        walk(top)
        uneven = lambda t: t.count("„") - len(re.findall("[“”\"]", t))
        if uneven(" ".join(texts)):  # a quotation can go over several paragraphs, but it ends in its article
            out += [f"Anführungszeichen in „{' '.join(t.split())[:80]}“" for t in texts if uneven(t)]
        out += [f"Trennung in „{m[0]}“" for t in texts for m in re.finditer(r"\w+[.,:;]-\s\w+", t)]
    here = {x.leaf for x in reader.items}
    out += [f"PDF-Seite {s.number}: Wörter in einer Abbildung, nicht übernommen: {' · '.join(' '.join(w[0] for w in x) for x in s.on_pictures)[:300]}" for s in reader.sheets if s.on_pictures and s.number in here]
    articles = [int(m[1]) for x in reader.items if isinstance(x, Line) and (m := re.match(r"\W?\s?Artikel (\d+)\b(?! (?:Abs|Buchst|Nr|Satz|und|bis|des|der))", x.text.strip()))]
    jumps = [(a, b) for a, b in zip(articles, articles[1:]) if b > a + 1 and not set(range(a + 1, b)) & set(articles)]
    out += [f"Nummerierung: nach Artikel {a} folgt Artikel {b}" for a, b in jumps]
    return out + [f"Nummerierung: nach „{a}“ folgt „{b}“" for a, b in gaps(getattr(reader, "tree", []))]


def in_file(x: dict, issue: list[dict]) -> tuple[dict, list[dict]]:
    """See archive.within(). The index does not give the page of every notice: one can stand on the last page of the file."""
    if file_of(x).parent != archive.FOLDER:
        return x, issue
    length = pages(file_of(x))
    x, here = archive.within(x, issue, length)
    if (KEPT / f"{file_of(x).stem}-p{length:03}.json.gz").exists():
        items = scan(file_of(x), length, length).items
        here += [{**y, "pdf_page": length} for y in issue if not y["page"] and treaties.find(items, y["title"]) is not None]
    return x, here


def by_print(x: dict, issue: list[dict]) -> tuple[dict, list[dict]] | None:
    """The pages of the PDF from the numbers printed on them: in some issues the index counts wrongly, or the PDF has a page twice."""
    at = archive.printed(file_of(x))
    if x["page"] not in at:
        return None
    here = [{**y, "pdf_page": at[y["page"]]} for y in issue if y["page"] in at]
    last = min((y["pdf_page"] for y in here if y["page"] > x["page"]), default=pages(file_of(x)))
    span = [n for n in range(at[x["page"]], last + 1) if (KEPT / f"{file_of(x).stem}-p{n:03}.json.gz").exists()]
    for y in (y for y in issue if not y["page"]):  # the index does not give the page of every notice
        if n := next((n for n in span if treaties.find(scan(file_of(x), n, n).items, y["title"]) is not None), None):
            here.append({**y, "pdf_page": n})
    here.sort(key=lambda y: (y["pdf_page"], int(y["id"].rsplit("-", 1)[1])))
    return next(y for y in here if y["id"] == x["id"]), here


def safe(job: tuple) -> tuple:
    held = []
    job = in_file(*job)
    length = pages(file_of(job[0]))
    if cut_off(*job):
        return job[0]["id"], "", {}, [f"the source has only {length} pages of this issue"]

    def keep(*args):
        held.append(scan(*args))
        return held[0]
    try:
        job = (job[0], once(*job))
        ident, body, facts, errors = treaties.convert(*job, scan=keep)
        if errors and re.match("the (?:end|beginning) was not found", errors[0]):
            held.clear()
            issue = as_printed(*job)
            ident, body, facts, errors = treaties.convert(next(y for y in issue if y["id"] == ident), issue, scan=keep)
        if errors and re.match("the (?:end|beginning) was not found", errors[0]) and file_of(job[0]).parent != archive.FOLDER and (other := by_print(*job)):
            held.clear()
            job = (other[0], as_printed(*other))
            ident, body, facts, errors = treaties.convert(next(y for y in job[1] if y["id"] == ident), job[1], scan=keep)
        if held:
            errors = errors + ([held[0].incomplete] if held[0].incomplete else []) + [n for n in held[0].notes if "imprint" in n]
            facts["doubts"] = places(held[0])
        if file_of(job[0]).parent == archive.FOLDER:
            if ident in archive.CUT:
                errors = errors + ["the file of the archive lacks the last page"]
        return ident, body, facts, errors
    except Exception as error:  # noqa: BLE001 - every entry that fails is reported
        return job[0]["id"], "", {}, [repr(error)[:300]]


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--id", action="append")
    parser.add_argument("--year", type=int, action="append")
    parser.add_argument("--list", action="store_true")
    parser.add_argument("--read", action="store_true")
    parser.add_argument("--every", type=int, default=1, help="a sample: every n-th entry")
    parser.add_argument("--max-pages", type=int, default=1000)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    _, issues = entries()
    for x in (x for issue in issues.values() for x in issue if x["title"] == "Abschlußhinweis"):
        x["title"] = "Hinweis"  # as it is printed
    for x in (x for issue in issues.values() for x in issue if "karnbodschan" in x["title"]):
        x["title"] = x["title"].replace("karnbodschan", "kambodschan")  # the index has this treaty twice, once misread
    wanted = [x for issue in issues.values() for x in issue if (x["year"] < FIRST_DIGITAL or x["id"] in (args.id or [])) and x["pdf_page"] and kind_of(x["title"])]  # later ones only by name
    wanted.sort(key=lambda x: (-x["year"], -x["number"], x["pdf_page"]))
    if args.list:
        print(len(wanted), sorted(Counter(x["year"] for x in wanted).items()))
        return 0
    wanted = [x for x in wanted if (not args.id or x["id"] in args.id) and (not args.year or x["year"] in args.year)]
    wanted = [x for x in wanted if (x["num_pages"] or 1) <= args.max_pages][::args.every]
    if args.read:
        with ThreadPoolExecutor(6) as pool:
            unique = list({file_of(x).name: x for x in wanted}.values())
            for x, error in zip(unique, pool.map(download, unique)):
                if error:
                    print("NOT DOWNLOADED", x["id"], error)
        need: dict[Path, set[int]] = {}
        for x in wanted:
            if file_of(x).exists() and not cut_off(*(job := in_file(x, issues[x["year"], x["number"]]))):
                need.setdefault(file_of(x), set()).update(span(*job))
                if args.id and file_of(x).parent != archive.FOLDER and x["page"] in (at := archive.printed(file_of(x))):  # see by_print()
                    after = min((at[y["page"]] for y in issues[x["year"], x["number"]] if y["page"] in at and y["page"] > x["page"]), default=pages(file_of(x)))
                    need[file_of(x)].update(range(at[x["page"]], after + 1))
        print(sum(map(len, need.values())), "pages in", len(need), "issues", flush=True)
        failed = 0

        def read(job: tuple[Path, int]) -> str | None:
            try:
                read_page(*job)
            except Exception as error:  # noqa: BLE001 - what is missing is read by the next run
                return repr(error)[:200]
        with ThreadPoolExecutor(12) as pool:
            jobs = [(path, n) for path, numbers in need.items() for n in sorted(numbers)]
            for k, (job, error) in enumerate(zip(jobs, pool.map(read, jobs)), 1):
                if error:
                    failed += 1
                    print("NOT READ", job[0].name, job[1], error, flush=True)
                if k % 1000 == 0:
                    print(k, "of", len(jobs), flush=True)
        print(failed, "pages failed")
        print("paid so far:", (KEPT / "pages-used.txt").read_text())
        return 0
    by_id = {x["id"]: x for x in wanted}
    folder = RAW / "scan-samples"  # what each run read, also where it failed
    folder.mkdir(exist_ok=True)
    report = RAW / "scans-failed.json"
    failed = json.loads(report.read_text(encoding="utf-8")) if report.exists() else {}
    good = 0
    vocabulary()  # once, before the processes divide
    with ProcessPoolExecutor(args.workers) as pool:
        for ident, body, facts, errors in pool.map(safe, [(x, issues[x["year"], x["number"]]) for x in wanted]):
            good += not errors
            failed.pop(ident, None)
            if errors:
                failed[ident] = errors
            if not args.dry_run:
                if errors:
                    drop(OUT / f"{ident}.md")
                else:
                    treaties.write(by_id[ident], body, facts, {"recognised": True, "uncertain": facts["doubts"], "generated_by": "pipeline/germany/scan_treaties.py"})
            (folder / f"{ident}.md").write_text(body, encoding="utf-8")
            print("FAIL" if errors else "ok", ident, by_id[ident]["title"][:80], "|", len(body), "doubts", len(facts.get("doubts", [])), "pictures", facts.get("pictures"),
                  "alone", facts.get("alone"), facts.get("foreign"), "|", "; ".join(errors)[:260], flush=True)
    report.write_text(json.dumps(failed, ensure_ascii=False, indent=1), encoding="utf-8")
    print(good, "of", len(wanted), "passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
