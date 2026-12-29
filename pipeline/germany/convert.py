#!/usr/bin/env python3
"""Laws, regulations and other federal texts of Germany, from gesetze-im-internet.de. Standard library only.

  python pipeline/germany/convert.py --fetch            download what changed on the official site
  python pipeline/germany/convert.py --sample           the texts of sample.txt
  python pipeline/germany/convert.py --id bgb           one text (repeatable)
  python pipeline/germany/convert.py --all --dry-run    test every text, write nothing

See pipeline/GERMANY_PIPELINE.md.
"""
from __future__ import annotations

import argparse
import datetime
import json
import os
import re
import shutil
import sys
import xml.etree.ElementTree as ET
import zipfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "pipeline"))

from common.frontmatter import render_frontmatter  # noqa: E402
from common.law_markdown import render_body  # noqa: E402
from germany import check  # noqa: E402
from germany.gii_parser import NAME, PICTURES, Parser, Unknown, plain  # noqa: E402
from germany.kinds import kind_of  # noqa: E402
from germany.references import References, Target, linker, names_of  # noqa: E402
from germany.validity import validity  # noqa: E402

RAW = ROOT / "data/raw/germany"
STATIC = ROOT / "site/static"
COLLECTIONS = ("laws", "regulations", "notices")


def load(ident: str) -> tuple[bytes, zipfile.ZipFile]:
    archive = zipfile.ZipFile(RAW / "xml" / f"{ident}.zip")
    names = [n for n in archive.namelist() if n.endswith(".xml")]
    if len(names) != 1:
        raise Unknown(f"{len(names)} XML files in the archive")
    return archive.read(names[0]), archive


def index() -> dict[str, dict]:
    """The names of every text of the source, to know which name belongs to one text only."""
    file = RAW / "index.json"
    archives = sorted((RAW / "xml").glob("*.zip"))
    newest = max(p.stat().st_mtime for p in archives)
    if file.exists() and file.stat().st_mtime >= newest:
        return json.loads(file.read_text(encoding="utf-8"))
    out = {}
    for path in archives:
        head = ET.fromstring(load(path.stem)[0]).find("norm/metadaten")
        out[path.stem] = {"long_title": plain(head.find("langue")), "short_title": plain(head.find("kurzue")) or None,
                          "date": plain(head.find("ausfertigung-datum"))}
    file.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    return out


def frontmatter(meta: dict, ident: str, kind: str, retrieved: str, body: str) -> str:
    statements = meta["statements"]
    fields = {
        "title": meta["title"], "long_title": meta["long_title"], "short_title": meta["short_title"],
        "abbreviation": meta["abbreviation"], "abbreviations": meta["abbreviations"], "kind": kind,
        "publication_date": meta["date"] if meta["date"] and not meta["date"].startswith("0000") else None,
        "published_in": meta["published_in"],
        "amended": [t for k, t in statements if k in ("Stand", "Neuf")],
        "not_included": [t for k, t in statements if k == "Hinweis" and "nicht berücksichtigt" in t],
        "remarks": [t for k, t in statements if k == "Sonst" or k == "Hinweis" and "nicht berücksichtigt" not in t],
        **validity([t for k, t in statements if k == "Aufh"]),
        "not_shown": len(re.findall(r"nicht darstellbar", body)) or None,
        "missing_text": meta["empty"] or None, "text_from": meta["text_from"],
        "text_version": "consolidated", "source_name": NAME, "source_url": f"https://www.gesetze-im-internet.de/{ident}/",
        "source_retrieved_at": retrieved, "generated_by": "pipeline/germany/convert.py",
    }
    unknown = {k for k, _ in statements} - {"Stand", "Neuf", "Hinweis", "Sonst", "Aufh"}
    if unknown:
        raise Unknown(f"statements of the kind {unknown}")
    return render_frontmatter([f"{k}: {json.dumps(v, ensure_ascii=False)}" for k, v in fields.items() if v not in (None, [], "")])


def read(ident: str):
    try:
        xml, _ = load(ident)
        p = Parser(ident, xml).parse()
        collection, kind = kind_of(ident, p.meta["long_title"])
        return ident, (Target(collection, p.meta["date"], p.links), kind), None
    except (Unknown, KeyError, ValueError) as error:
        return ident, None, repr(error)


def targets_of() -> dict[str, Target]:
    """Where links can lead to, for the texts of other sources."""
    idents = sorted(p.stem for p in (RAW / "xml").glob("*.zip"))
    with ProcessPoolExecutor(min(max(1, (os.cpu_count() or 2) - 2), 8)) as pool:
        return {i: found[0] for i, found, error in pool.map(read, idents, chunksize=16) if not error}


_shared: dict = {}


def _start(targets: dict[str, Target], names: dict[str, str]) -> None:
    # The site turns links between files into links between pages for these two folders (scripts/text-pages.js).
    _shared.update(targets=targets, references=References(names, targets, {"laws", "regulations"}))


def write(job: tuple[str, str, bool]) -> tuple[str, list[str], list[str], int]:
    """Parses, links, renders and checks one text: (id, errors, jumps in its numbers, links made)."""
    ident, kind, dry_run = job
    targets, references = _shared["targets"], _shared["references"]
    references.made = 0
    xml, archive = load(ident)
    p = Parser(ident, xml).parse()
    collection = targets[ident].collection
    references.apply(p.law, targets[ident])
    body = render_body(p.law, {"amended": ""}, linker(targets, collection))
    retrieved = datetime.date.fromtimestamp((RAW / "xml" / f"{ident}.zip").stat().st_mtime).isoformat()
    try:
        fm = frontmatter(p.meta, ident, kind, retrieved, body)
    except Unknown as error:
        return ident, [repr(error)], [], 0
    errors = check.compare(xml, body) + check.broken_links(body)
    lacking = p.pictures - set(archive.namelist())
    errors += [f"pictures that the archive lacks: {sorted(lacking)}"] if lacking else []
    if not errors and not dry_run:
        folder = ROOT / collection / "germany"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / f"{ident}.md").write_text(fm + body, encoding="utf-8", newline="\n")
        pictures = STATIC / PICTURES.lstrip("/") / ident
        shutil.rmtree(pictures, ignore_errors=True)
        for name in sorted(p.pictures):
            pictures.mkdir(parents=True, exist_ok=True)
            (pictures / name).write_bytes(archive.read(name))
    return ident, errors, check.gaps(body), references.made


def gaps_report(jumps: dict[str, list[str]], failed: dict[str, list[str]]) -> str:
    """What the pages lack or leave open, text by text."""
    found: dict[str, list[str]] = {k: [] for k in ("missing_text", "not_shown", "not_included", "ending")}
    for collection in COLLECTIONS:
        for file in sorted((ROOT / collection / "germany").glob("*.md")):
            head = file.read_text(encoding="utf-8").split("\n---\n", 1)[0]
            values = {k: json.loads(v) for k, v in re.findall(r"^(\w+): (.*)$", head, re.M) if v.startswith(('"', "[", "t")) or v.isdigit()}
            name = f"- [{values.get('long_title')}](../../{collection}/germany/{file.name})"
            for key, lines in found.items():
                if key in values and not (key == "ending" and "last_day" in values):
                    more = {"not_shown": f": {values[key]}×", "missing_text": ""}.get(key) if key in ("not_shown", "missing_text") else ": " + "; ".join(values[key])
                    lines.append(name + more)
    parts = [("Not converted", [f"- {i}: {'; '.join(e)}" for i, e in sorted(failed.items())]),
             ("Only the heading: the source has no text", found["missing_text"]),
             ("The source notes \"nicht darstellbar\" (cannot be shown) in the text", found["not_shown"]),
             ("Changes that the source has not put into the text yet", found["not_included"]),
             ("The source speaks of an end, but not of one certain day for the whole text", found["ending"]),
             ("A jump in the numbers of paragraphs", [f"- {i}: {'; '.join(g)}" for i, g in sorted(jumps.items())])]
    return "# Germany: what is missing or uncertain\n\nWritten by `pipeline/germany/convert.py --all`.\n" + "".join(
        f"\n## {title} ({len(lines)})\n\n" + ("\n".join(lines) or "None.") + "\n" for title, lines in parts)


def convert(idents: list[str], dry_run: bool, everything: bool = False) -> int:
    names = names_of(index())
    workers = min(len(idents), max(1, (os.cpu_count() or 2) - 2), 8)
    failed, jumps, links = {}, {}, 0
    with ProcessPoolExecutor(workers) as pool:
        parsed = {}
        for ident, found, error in pool.map(read, idents, chunksize=8):
            if error:
                failed[ident] = [error]
            else:
                parsed[ident] = found
    targets = {i: target for i, (target, _) in parsed.items()}
    with ProcessPoolExecutor(workers, initializer=_start, initargs=(targets, names)) as pool:
        for ident, errors, gaps, made in pool.map(write, [(i, kind, dry_run) for i, (_, kind) in parsed.items()], chunksize=8):
            links += made
            if errors:
                failed[ident] = errors
            elif gaps:
                jumps[ident] = gaps
    for ident, errors in sorted(failed.items()):
        print(f"FAIL  {ident}", *errors, sep="\n        ")
    count = {c: sum(t.collection == c and i not in failed for i, t in targets.items()) for c in COLLECTIONS}
    print(f"{len(idents) - len(failed)} of {len(idents)} passed{' (nothing written)' if dry_run else ''}; {count}; {links} links; "
          f"{len(jumps)} with a jump in their numbers")
    if everything and not dry_run:
        report = ROOT / "data/germany/gaps.md"
        report.parent.mkdir(parents=True, exist_ok=True)
        report.write_text(gaps_report(jumps, failed), encoding="utf-8", newline="\n")
    for ident, found in jumps.items():
        print(f"jump  {ident}", *found[:4], sep="\n        ")
    return 1 if failed else 0


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--fetch", action="store_true")
    which = parser.add_mutually_exclusive_group()
    which.add_argument("--id", action="append")
    which.add_argument("--sample", action="store_true")
    which.add_argument("--all", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    if args.fetch:
        from germany.fetch import fetch
        fetch(RAW)
    if args.sample:
        idents = [line.split("#")[0].strip() for line in (Path(__file__).parent / "sample.txt").read_text(encoding="utf-8").splitlines()]
    else:
        idents = args.id or (sorted(p.stem for p in (RAW / "xml").glob("*.zip")) if args.all else [])
    return convert([i for i in idents if i], args.dry_run, args.all) if any(idents) else 0


if __name__ == "__main__":
    raise SystemExit(main())
