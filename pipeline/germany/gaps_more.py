#!/usr/bin/env python3
"""What is missing from the guidelines, the agreement orders and the treaties -> data/germany/gaps-more.md.

Run it last. It also takes the laws and regulations that gazette_texts.py filled off the list in data/germany/gaps.md.
"""
from __future__ import annotations

import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data/raw/germany"
sys.path.insert(0, str(ROOT / "pipeline"))

from germany import recent_treaties  # noqa: E402
from germany.treaties import FIRST_DIGITAL, entries, kind_of  # noqa: E402


def head(path: Path) -> str:
    return path.read_text(encoding="utf-8").split("\n---\n", 1)[0]


def title(path: Path) -> str:
    return json.loads(re.search(r"^title: (.*)$", head(path), re.M)[1])


def pages(folder: str) -> list[Path]:
    return sorted(p for p in (ROOT / folder / "germany").glob("*.md") if p.name not in ("index.md", "page.md") and not (folder == "treaties" and "\nmissing_text: true" in head(p)))


def link(path: Path) -> str:
    return f"[{title(path)}](../../{path.relative_to(ROOT).as_posix()})"


def heading_only() -> int:
    """The list of laws and regulations without a text, without those that have one now."""
    report = ROOT / "data/germany/gaps.md"
    text = report.read_text(encoding="utf-8")
    start = text.index("## Only the heading")
    end = text.index("\n## ", start + 5)
    rows = [x for x in text[start:end].split("\n") if x.startswith("- ")]
    kept = [x for x in rows if "\nmissing_text: true" in head(ROOT / re.search(r"\]\(\.\./\.\./([^)]*\.md)\)", x)[1])]
    part = f"## Only the heading: neither the source nor a digital gazette has the text ({len(kept)})\n\n" + "\n".join(kept) + "\n"
    report.write_text(text[:start] + part + text[end:], encoding="utf-8", newline="\n")
    return len(kept)


def main() -> int:
    wanted, issues = entries()
    failed = json.loads((RAW / "bgbl2/failed.json").read_text(encoding="utf-8"))
    done = {p.stem for p in pages("treaties")}
    lost = [x for x in wanted if x["id"] not in done]
    recent = recent_treaties.entries()
    recent_lost = {n: t for n, t in recent.items() if recent_treaties.name(n) not in done}
    recent_failed = json.loads((RAW / "bgbl/failed.json").read_text(encoding="utf-8"))
    recent_done = len(recent) - len(recent_lost)
    silent = [x["id"] for x in lost if x["id"] not in failed]
    scans = [x for xs in issues.values() for x in xs if x["year"] < FIRST_DIGITAL and kind_of(x["title"])]
    report = RAW / "bgbl2/scans-failed.json"
    scans_failed = json.loads(report.read_text(encoding="utf-8")) if report.exists() else {}
    scans_lost = [x for x in scans if x["id"] in scans_failed and x["id"] not in done]
    older = Counter(x["year"] // 10 * 10 for x in scans if x["id"] not in done and x["id"] not in scans_failed)
    scans_done = sum(x["id"] in done for x in scans)
    no_page = [x for xs in issues.values() for x in xs if x["year"] >= FIRST_DIGITAL and not x["pdf_page"] and kind_of(x["title"])]
    guidelines, orders = pages("guidelines"), pages("extension-orders")
    broken = [p for p in guidelines if "\npictures_missing:" in head(p)]
    annexes = sum(int(m[1]) for p in guidelines if (m := re.search(r"^annex_files: (\d+)", head(p), re.M)))
    cut = [p for p in pages("treaties") if "\npictures_left_out:" in head(p)]
    out = [
        "# Germany: what is missing from the guidelines, the agreement orders and the treaties", "",
        "Written by `pipeline/germany/gaps_more.py`.", "",
        f"## Treaties of {FIRST_DIGITAL}–2022 that were not converted ({len(lost)})", "",
        f"{len(done) - recent_done - scans_done} treaties are there. These failed the check against a second reading of the PDF, or are scans:", "",
        *[f"- {x['title']} — BGBl. {x['year']} II Nr. {x['number']}, S. {x['page']}: {'; '.join(failed.get(x['id'], ['not tried']))[:160]}" for x in lost], "",
        f"## Treaties before {FIRST_DIGITAL} that could not be converted from the scan ({len(scans_lost)})", "",
        f"{scans_done} treaties from scans are there. These failed:", "",
        *[f"- {x['title']} — BGBl. {x['year']} II Nr. {x['number']}, S. {x['page']}: {'; '.join(scans_failed[x['id']])[:160]}" for x in scans_lost], "",
        f"## Treaties before {FIRST_DIGITAL}: scans that were not read yet ({sum(older.values())})", "",
        *[f"- {decade}–{decade + 9}: {n}" for decade, n in sorted(older.items())], "",
        f"## Treaties since 2023 that were not converted ({len(recent_lost)})", "",
        f"{recent_done} treaties are there, from recht.bund.de. Not there:", "",
        *[f"- {t} — BGBl. {n.replace('/', ' II Nr. ')}: {'; '.join(recent_failed.get(n, ['not tried']))[:160]}" for n, t in recent_lost.items()], "",
        f"## Treaties without a page number in the index of OffeneGesetze ({len(no_page)})", "",
        *[f"- {x['title']} — BGBl. {x['year']} II Nr. {x['number']}" for x in no_page], "",
        f"## Treaties with pictures that are only in the original ({len(cut)})", "", *[f"- {link(p)}" for p in cut], "",
        "## Agreement orders", "",
        f"{len(orders)} notices are there. Agreements in the list of the ministry whose notice has no number of the online Bundesanzeiger,",
        "as a rule from before 2012, are missing: their notices are not online.", "",
        f"## Guidelines: pictures that the source itself does not deliver ({len(broken)})", "", *[f"- {link(p)}" for p in broken], "",
        f"## Guidelines: annexes that are only PDF files, linked to the source ({annexes})", "",
        *[f"- {link(p)}" for p in guidelines if "\nannex_files:" in head(p)], "",
    ]
    (ROOT / "data/germany/gaps-more.md").write_text("\n".join(out), encoding="utf-8", newline="\n")
    print(f"treaties since 2023: {recent_done} done, {len(recent_lost)} not; before: {len(done) - recent_done} done, {len(lost)} not ({len(silent)} not tried), {sum(older.values())} before {FIRST_DIGITAL}, {len(no_page)} without a page; "
          f"{len(cut)} with pictures left out; guidelines {len(guidelines)}, orders {len(orders)}; laws and regulations with a heading only: {heading_only()}")
    return 1 if silent else 0


if __name__ == "__main__":
    raise SystemExit(main())
