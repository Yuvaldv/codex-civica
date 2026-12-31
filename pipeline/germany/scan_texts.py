#!/usr/bin/env python3
"""The text of laws, regulations and notices of which only a scan of the Bundesgesetzblatt exists. Pages that Google Vision
has not read yet cost money (scan_pdf.py: kept answers, one limit for everything).

  python pipeline/germany/convert.py --all, gazette_texts.py        first: they write the pages, without these texts
  python pipeline/germany/scan_texts.py [--dry-run] [--id eheanerkg]

The page says that it was read from a scan (recognised) and lists the words that no second source confirms (uncertain).
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.request
from collections import Counter
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "pipeline"))

from common.law_markdown import render_body  # noqa: E402
from common.law_model import Law, Run, Source  # noqa: E402
from germany import check  # noqa: E402
from germany.gazette_pdf import Line, _cut, wrap  # noqa: E402
from germany.gazette_texts import fill, squeeze, start  # noqa: E402
from germany.orders import letters  # noqa: E402
from germany.scan_pdf import ScanReader  # noqa: E402
from germany.treaties import _text, lines_apart, order, plain  # noqa: E402

RAW = ROOT / "data/raw/germany/scans"
MEDIA = "https://media.offenegesetze.de/"
ONE, TWO = "Bundesgesetzblatt Teil I", "Bundesgesetzblatt Teil II"
BY, BAVARIAN = "https://www.verkuendung-bayern.de/files/gvbl/", "Bayerisches Gesetz- und Verordnungsblatt"  # 1946: German beside English
HE, HESSIAN = "https://starweb.hessen.de/cache/GVBL/", "Gesetz- und Verordnungsblatt für Groß-Hessen"
# id: (file, first page, last page, the first words, the first words of what follows, Fundstelle, name)
TEXTS = {
    "laws/eheanerkg": ("bgbl1/1950/bgbl1_1950_27.pdf", 8, 8, "Gesetz über die Anerkennung", None, "BGBl. 1950 Nr. 27, S. 226", "Bundesgesetzblatt"),
    "laws/stvghbetr_ndv": ("bgbl1/1965/bgbl1_1965_53.pdf", 14, 14, "Gesetz zur Änderung der Haftungshöchstbeträge", None, "BGBl. 1965 I Nr. 53, S. 1362", ONE),
    "laws/wobau_ndg_1965": ("bgbl1/1965/bgbl1_1965_43.pdf", 1, 24, "Gesetz zur verstärkten Eigentumsbildung", None, "BGBl. 1965 I Nr. 43, S. 945", ONE),
    "laws/sozsichabk1985rvbgdvbgcang": ("bgbl2/1988/bgbl2_1988_2.pdf", 2, 42, "Gesetz zu dem Abkommen vom 14. November 1985", "Bekanntmachung der Vereinbarung zwischen", "BGBl. 1988 II Nr. 2, S. 26", TWO),
    "regulations/intwarenbez_bkv": ("bgbl2/1986/bgbl2_1986_38.pdf", 31, 62, "Verordnung zu dem Internationalen Übereinkommen", None, "BGBl. 1986 II Nr. 38, S. 1067", TWO),
    "notices/bosaano": ("bgbl1/1950/bgbl1_1950_49.pdf", 4, 4, "Verwaltungsanordnung über die Einrichtung", "Bekanntmachung der Geschäftsordnung", "BGBl. 1950 Nr. 49, S. 768", "Bundesgesetzblatt"),
    "notices/wzg_35afgbek": ("bgbl1/1967/bgbl1_1967_47.pdf", 4, 4, "Bekanntmachung zu § 35 des Warenzeichengesetzes", "Bekanntmachung zu § 35 des Warenzeichengesetzes", "BGBl. 1967 I Nr. 47, S. 840", ONE),
    "notices/wzg_4edlmetbek": ("bgbl1/1986/bgbl1_1986_27.pdf", 16, 16, "Bekanntmachung zu § 4 des Warenzeichengesetzes", None, "BGBl. 1986 I Nr. 27, S. 912", ONE),
    "notices/bkorgerl1994bek": ("bgbl1/1994/bgbl1_1994_87.pdf", 59, 59, "Bekanntmachung des Organisationserlasses", None, "BGBl. 1994 I Nr. 87, S. 3667", ONE),
    "notices/bkorgerl1995-05bek": ("bgbl1/1995/bgbl1_1995_31.pdf", 24, 24, "Bekanntmachung des Organisationserlasses", None, "BGBl. 1995 I Nr. 31, S. 840", ONE),
    "notices/wbgart13inkrbek": ("bgbl1/2010/bgbl1_2010_18.pdf", 70, 70, "Bekanntmachung über das Inkrafttreten", "Hinweis auf Rechtsvorschriften", "BGBl. 2010 I Nr. 18, S. 534", ONE),
    "laws/g21_by": (BY + "1946/11/gvbl-1946-11.pdf", 4, 6, "Gesetz Nr. 21", "Gesetz Nr. 22", "GVBl. 1946 Nr. 11, S. 180", BAVARIAN),
    "laws/nsahndg_by": (BY + "1946/11/gvbl-1946-11.pdf", 6, 7, "Gesetz Nr. 22", "Verordnung Nr. 50", "GVBl. 1946 Nr. 11, S. 182", BAVARIAN),
    "laws/nsunrg_by_2": (BY + "1947/07/gvbl-1947-07.pdf", 5, 6, "Zweites Gesetz zur Wiedergutmachung", "Verordnung Nr. 113", "GVBl. 1947 Nr. 7, S. 81", BAVARIAN),
    "regulations/famnamv_by_3": (BY + "1948/03/gvbl-1948-03.pdf", 3, 4, "Dritte Verordnung zum Gesetz", "Verordnung Nr. 144", "GVBl. 1948 Nr. 3, S. 15", BAVARIAN),
    "laws/nsahndgg_he": (HE + "1946/00017.pdf", 2, 2, "Gesetz zur Ahndung", "Gesetz zur Wiedergutmachung", "GVBl. 1946 Nr. 17, S. 136", HESSIAN),
    "laws/nsunrg_he": (HE + "1946/00017.pdf", 2, 3, "Gesetz zur Wiedergutmachung", "Verordnung über die Errichtung", "GVBl. 1946 Nr. 17, S. 136", HESSIAN),
    "laws/nsunrg_he_2": (HE + "1946/00032.pdf", 7, 7, "Zweites Gesetz zur Wiedergutmachung", "Verordnung zur Ausführung", "GVBl. 1946 Nr. 32/33, S. 223", HESSIAN),
    "regulations/famnamv_he_3": (HE + "1948/00004.pdf", 1, 2, "Dritte Verordnung zum Gesetz", "Hessische Durchführungsverordnung", "GVBl. 1948 Nr. 4, S. 19", "Gesetz- und Verordnungsblatt für das Land Hessen"),
    "notices/reggerkl_einigvtr": ("bgbl2/1990/bgbl2_1990_35.pdf", 353, 354, "Gemeinsame Erklärung der Regierungen", None, "BGBl. 1990 II Nr. 35, S. 1237", TWO),
}

# Signs that may be specks on the paper, found by looking at the pages: (page of the PDF, sign, where it stands). They stay in the text.
SPECKS = {
    "laws/g21_by": [(4, ".", "geleistet wurde. sind nicht strafbar"), (4, ",", "die 1, Verordnung zur Durchführung"), (5, "..", "erfolgt durch Beschluß..")],
    "laws/nsahndg_by": [(7, ",", "unter den Voraus-,setzungen des Art. 1"), (7, "Staatsanwalt schaft", "auf Antrag der Staatsanwalt schaft")],
    "laws/nsunrg_by_2": [(5, "-", "seinen Sitz - hatte")],
    "laws/nsahndgg_he": [(2, "'", "die 'Einleitung eines Strafverfahrens"), (2, "\"", "gesetzt wurde. \""), (2, "*", "gemäß § 172* StPO."), (2, "=", "finden nicht statt. =")],
    "laws/nsunrg_he": [(3, "RGB).", "vom 24. 10. 1935 (RGB). 1253)"), (3, "(g)", "(g) dieVerordnung über außerordentliche"), (3, "ń", "nationalsozialistischen Gesetzeń"),
                       (3, "_", "(Aufhebung ein-_zelner Bestimmungen"), (3, "\"", "\"Zuständig ist das Landgericht"), (3, ",", "zuständig, in, dessen Bezirk"), (3, "dér", "dessen Bezirk dér Verurteilte"),
                       (3, "´", "ständigen Aufent-´halt"), (3, "..", "zu Grunde zu legen.."), (3, ".", "das Ober-.landesgericht"), (3, "=", "wegen Ver- = stoßes"),
                       (3, "..", "Entscheidung bedarf.."), (3, "f", "eine Bescheinigung. f")],
    "laws/nsunrg_he_2": [(7, ",", "das angemessene Maß, herabzusetzen"), (7, ",", "nicht mehr, in Betracht"), (7, "\"", "§ 2 \" Die Herabsetzung"), (7, "Ver handlung", "eine mündliche Ver handlung"),
                         (7, ".", ".(2) Das Gericht kann"), (7, ",", "Gerichtsbarkeit mehr, besteht"), (7, ".", "seinen. Wohnsitz"), (7, "'", "seine' Hinterbliebenen"),
                         (7, ".", "das Oberlandesgericht. entscheidet"), (7, "Groß Hessisches", "Groß Hessisches Staatsministerium")],
    "regulations/famnamv_he_3": [(1, "'", "die folgende vom'"), (1, ".", ". Länderrat nach Anhörung"), (1, ".", "und Vornamen. vom 5. Januar"), (1, "..", "dem 18.. August 1938"), (2, "Ģ", "zum Ģesetz über die Änderung")],
}


def address(file: str) -> str:
    return file if file.startswith("https://") else MEDIA + file


def download(file: str) -> Path:
    path = RAW / (f"gvbl-he-{'-'.join(file.split('/')[-2:])}" if file.startswith(HE) else file.rsplit("/", 1)[1])
    if not path.exists():
        RAW.mkdir(parents=True, exist_ok=True)
        with urllib.request.urlopen(urllib.request.Request(address(file), headers={"User-Agent": "Mozilla/5.0"}), timeout=300) as answer:
            data = answer.read()
        if not data.startswith(b"%PDF"):
            raise RuntimeError(f"{file} is no PDF")
        path.write_bytes(data)
    return path


def gaps(nodes: list) -> list[tuple[str, str]]:
    """Neighbours whose numbers do not follow each other."""
    out = []
    for node in nodes:
        before = None
        for c in node.children:
            m = re.fullmatch(r"(\(?)(\d+|[a-z])([.)])", c.number or "")
            here = (m[1], m[2].isdigit(), m[3], int(m[2]) if m[2].isdigit() else ord(m[2])) if m else None
            if here and before and here[:3] == before[0][:3] and here[3] not in (before[0][3] + 1, 1, ord("a")) and (before[1], c.number) != ("i)", "k)"):
                out.append((before[1], c.number))
            before = (here, c.number) if here else None
        out += gaps(node.children)
    return out


def even(items: list) -> None:
    """The Bavarian gazette of the first years after the war is printed unevenly: ink that looks bold is no heading. Its title is one."""
    title = next((k for k, x in enumerate(items[:9]) if isinstance(x, Line) and re.match(r"[Vv]om \d", x.text.strip())), -1)
    for k, x in enumerate(items):
        if not isinstance(x, Line):
            continue
        if k <= title:
            x.bold = x.centre = True
        elif not x.centre or x.x1 - x.x0 > 170:  # a column is about 200 wide
            x.bold = x.centre = False
            for run in x.runs:
                run.kind = "text" if run.kind == "b" else run.kind


def hessian(items: list, dropped: list[str]) -> list:
    """The Hessian gazette of 1946 to 1948: the head and the number of the page, and headings that stand beside a speck or a last line."""
    out = []
    for x in items:
        text = x.text.strip() if isinstance(x, Line) else ""
        if m := re.match(r"(?:\d{2,3} )?Wiesbaden, den .*Verordnungsblatt.*Nr\. ?[\d/ ]+$|\d{2,3}$", text):
            dropped.append(m[0])
            continue
        if (m := re.search(r"(?<=\.) (§\.? ?\d+)$", text)) and not re.search(r"\d\.$|des\.$", text[:m.start()]):
            cut = len(x.text.rstrip()) - len(m[1])
            head, left = replace(x, runs=_cut(x.runs, cut), centre=True, bold=True), cut
            for run in x.runs:
                run.text, left = run.text[:left], max(left - len(run.text), 0)
            sign = max(k for k, c in enumerate(x.chars) if "§" in c["text"])
            head.chars, x.chars = x.chars[sign:], x.chars[:sign]
            head.x0, x.x1 = head.chars[0]["x0"], x.chars[-1]["x1"]
            head.wide_gap = x.wide_gap = False
            head.gap = x.gap = 0.0
            out += [x, head]
            continue
        if out and re.match(r"\d{1,2}\. \d\d", text) and isinstance(out[-1], Line) and re.search(r" \d{1,2}\.$", out[-1].text.strip()):  # a date goes on in the next line
            out[-1].runs, out[-1].chars = [*out[-1].runs, Run(" "), *x.runs], [*out[-1].chars, *x.chars]
            continue
        if m := re.fullmatch(r"(\W*)((?:Artikel|§\.?) ?\d+)(\W*)", text):
            dropped.append(m[1] + m[3])
            x.runs, x.centre, x.bold = [Run(m[2])], True, True
        out.append(x)
    return out


def convert(ident: str) -> tuple[str, list[str], ScanReader, list]:
    file, first, last, begin, end, *_ = TEXTS[ident]
    numbers = list(range(first, last + 1))
    reader = ScanReader(download(file), numbers, tables=ident != "regulations/intwarenbez_bkv")  # tariff() reads that one
    errors = list(reader.notes)
    printed = letters("".join(w[0] for sheet in reader.sheets for w in sheet.words))
    whole = letters("".join(map(_text, reader.items)) + "".join(reader.dropped))
    if whole != printed:
        errors.append(f"letters lost {dict((printed - whole).most_common(9))}, added {dict((whole - printed).most_common(9))}")
    at = start(reader.items, begin)
    if file.startswith(HE) and at is not None:
        at = start(reader.items, begin, at + 1) or at  # before it stands the table of contents
    if at is None:
        return "", [*errors, "the beginning was not found"], reader, []
    until = start(reader.items, end, at + 1) if end else None
    if end and until is None:
        return "", [*errors, "the end was not found"], reader, []
    reader.items, reader.dropped = reader.items[at:until], []
    errors += order(reader.items, reader.raw(), reader.few)  # columns read across each other
    across = [(x.leaf, x.text.strip()[:60], "Reihenfolge der Wörter") for x in lines_apart(reader.items, plain(reader.raw()))[1]]
    reader.only_german()
    reader.same_signs()
    doubts = reader.doubts(numbers) + across + SPECKS.get(ident, [])
    reader.dropped = []
    before = letters("".join(map(_text, reader.items)))
    doubts += reader.tariff(download(file))
    dashes = lambda count: Counter({k: n for k, n in count.items() if k not in "–—·•"})  # tariff() counts them itself
    if TEXTS[ident][0].startswith((BY, HE)):
        even(reader.items)
    if file.startswith(HE):
        reader.items = hessian(reader.items, reader.dropped)
    nodes = wrap(reader.nodes())
    doubts += [(0, b, f"nach „{a}“ folgt „{b}“") for a, b in gaps(nodes)]
    law = Law(ident, "germany", "de", "", "as_enacted", Source("", "", "", "", "", ""), body=nodes)
    body = render_body(law, {}, lambda run: None).split("\n", 1)[1].lstrip("\n")
    if re.search(r"[a-zäöüß,]$", re.sub(r"<[^>]*>", "", body.rstrip())) and len(body.rstrip().rsplit("\n- ", 1)[-1]) > 150:
        errors.append("the text stops in the middle of a sentence")
    ours = letters("".join(check.page_words(body)) + "".join(reader.dropped))
    if dashes(ours) != dashes(before) if ident == "regulations/intwarenbez_bkv" else ours != before:
        errors.append(f"page: letters lost {dict((before - ours).most_common(9))}, added {dict((ours - before).most_common(9))}")
    folder, name = ident.split("/")
    title = json.loads(re.search(r"^title: (.*)$", (ROOT / folder / "germany" / f"{name}.md").read_text(encoding="utf-8"), re.M)[1])
    opening = re.match(r"(?:## (.*?) <span[^>]*>\n+)(?:## (.*?) <span[^>]*>\n+|- (.*)\n+)?", body)
    for m in (opening, re.match(r"## (.*?) <span[^>]*>\n+", body)):
        if m and squeeze(" ".join(x for x in m.groups() if x)) == squeeze(title):
            body = body[m.end():]  # the title of the page
            break
    return body, errors, reader, doubts


def mark(ident: str, doubts: list, printed_first: int) -> None:
    folder, name = ident.split("/")
    path = ROOT / folder / "germany" / f"{name}.md"
    head, page = path.read_text(encoding="utf-8").removeprefix("---\n").split("\n---\n", 1)
    lines = [x for x in head.split("\n") if not re.match(r"recognised:|uncertain:", x)]
    at = next(i for i, x in enumerate(lines) if x.startswith("wording_source_url:")) + 1
    places = [f"S. {printed_first + n}: Reihenfolge der Wörter in „{word}“" if around == "Reihenfolge der Wörter" else f"S. {printed_first + n}: „{word}“ in „{around}“" if n >= 0 else f"Nummerierung: {around}" for n, word, around in doubts]
    lines[at:at] = ["recognised: true", *([f"uncertain: {json.dumps(places, ensure_ascii=False)}"] if places else [])]
    path.write_text("---\n" + "\n".join(lines) + "\n---\n" + page, encoding="utf-8", newline="\n")


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--id", action="append")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    bad = 0
    todo = [k for k in TEXTS if not args.id or k.split("/")[1] in args.id]
    for ident in todo:
        body, errors, reader, doubts = convert(ident)
        file, first, _, _, _, cited, name = TEXTS[ident]
        changed = [f"{a} -> {b}" for sheet in reader.sheets for a, b in sheet.changed]
        print("FAIL" if errors else "ok", ident, len(body), "| doubts", len(doubts), "| second reading", ", ".join(changed)[:300], "|", "; ".join(errors)[:600], flush=True)
        if errors:
            bad += 1
        elif not args.dry_run:
            fill((*ident.split("/"), *[None] * 5, cited, name, f"{address(file)}#page={first}"), body)
            mark(ident, [(n - first, w, a) for n, w, a in doubts], int(cited.rsplit(" ", 1)[1]))
    print(f"{len(todo) - bad} of {len(todo)} passed")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
