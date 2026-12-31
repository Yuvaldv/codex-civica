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
from common.law_model import Law, Run, Source, flatten  # noqa: E402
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
# The Reich Law Gazette, printed in black letter: scans of the Internet Archive, one file for each year of Teil I.
IA, REICH = "https://archive.org/download/reichsgesetzblatt-teil-1-1939/Reichsgesetzblatt%20%2C%20Teil%201%2C%20{}_text.pdf", "Reichsgesetzblatt Teil I"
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
    "laws/bierstgemw_g": (IA.format(1919), 593, 594, "(Nr. 6780) Gesetz", "(Nr. 6781) Bekanntmachung", "RGBl. 1919 Nr. 69, S. 345", "Reichs-Gesetzblatt"),
    "laws/bierstgemby_bag": (IA.format(1919), 847, 849, "(Nr. 6910) Gesetz", "(Nr. 6911) Bekanntmachung", "RGBl. 1919 Nr. 121, S. 599", "Reichs-Gesetzblatt"),
    "laws/uvg_ndg_3": (IA.format(1928), 457, 462, "Drittes Gesetz über Änderungen", "Verordnung über Änderung der Ausführungs", "RGBl. 1928 I Nr. 44, S. 405", REICH),
    "regulations/uvtr_gerv": (IA.format(1929), 154, 156, "Verordnung über Träger", None, "RGBl. 1929 I Nr. 21, S. 104", REICH),
    "notices/rrherl": (IA.format(1938), 1847, 1848, "Erlaß des Führers und Reichskanzlers über die Ernennung", "Verordnung über die Einführung", "RGBl. 1938 I Nr. 200, S. 1669", REICH),
    "notices/priseno": (IA.format(1939), 1619, 1627, "Prisenordnung", "Prisengerichtsordnung", "RGBl. 1939 I Nr. 161, S. 1585", REICH),
    "notices/prisengo": (IA.format(1939), 1627, 1633, "Prisengerichtsordnung", None, "RGBl. 1939 I Nr. 161, S. 1593", REICH),
    "notices/rbkpr_serl": (IA.format(1940), 1121, 1121, "Erlaß des Führers und Reichskanzlers über die Ermächtigung", None, "RGBl. 1940 I Nr. 139, S. 1073", REICH),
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


# Black letter: places where both readings fail, read by eye on the picture of the page. "·": a speck, no sign.
SEEN = {
    "laws/bierstgemw_g": {
        593: [("verfaffunggebende", "verfassunggebende"), ("Höchstbetrag", "Höchstbetrags")],
        594: [("aur", "auf")]},
    "laws/bierstgemby_bag": {
        847: [("_", "·"), ("dein", "dem")],
        848: [("fiebzig", "siebzig"), (". 600", "· 600"), ("Schnerbruchstellen", "Zehnerbruchstellen")],
        849: [("vorherigem .", "vorherigem ·"), ("Abs ,", "Abs ."), ("§ &", "§ 8"), ("den :", "den ·"), ("sind :", "sind ."), ("Juli :", "Juli ·"), ("4", "·"), ("der . Finanzen :", "der · Finanzen ·")]},
    "laws/uvg_ndg_3": {
        457: [("G. 410", "· ·"), ("Ent", "Ent-"), ("deflamatorischen", "deklamatorischen"), ("3a", "„3a")],
        458: [("'", "·"), ("Reichsversorgungsgeseyes", "Reichsversorgungsgesetzes"), ("Unfallfürsorgegesezes", "Unfallfürsorgegesetzes"), ("eine Rente", "„eine Rente"),
              ("Schwerettungen", "Schwe-¦rettungen"), ("verlegte", "verletzte"), ("drei .", "drei- ·")],
        459: [("Sustimmung", "Zustimmung"), ("einen Ber", "einen Ver-"), ("Berufs oder", "Berufs- oder"), ("ein Erwerbs", "ein Erwerbs-"), ("folgende Vorschriften ein", "folgende Vorschriften ein-"), ("für Bau", "für Bau-"), ("Fuhrwerfs-", "Fuhrwerks-")],
        460: [("der Gewerbszweige", "„der Gewerbszweige"), ("Worte und Tätig", "Worte „und Tätig-"), ("feiten", "keiten"), ("Worte und des", "Worte „und des"), ("Worte des", "Worte „,_des"), ("Bolfszahl", "Volkszahl"), ("Worte ,", "Worte_ „⁀"), ("be", "be-"), ("fie", "sie")],
        461: [("Bereinigung", "Vereinigung"), ("Ver . faffung", "Ver- · fassung")],
        },
    "regulations/uvtr_gerv": {
        154: [],
        155: [("Nahrungsmittel", "Nahrungsmittel-⁀"), (". 5. Die", "· 5. Die")],
        156: [("satzungen der Genossenschaften", "Satzungen der Genossenschaften"), ("teil", "teil-")]},
    "notices/rrherl": {
        1847: [("Beamtenverhältniffes", "Beamtenverhältnisses")]},
    "notices/priseno": {
        1619: [("Feinbliche", "Feindliche"), ("nor", "vor")],
        1620: [("nich :", "nicht ·"), ("Eigen", "Eigen-")],
        1621: [("E8", "Es"), ("find", "sind")],
        1622: [("die Streit", "die Streit-"), ("( i )", "( 1 )")],
        1625: [("sehen", "setzen"), ("fommando", "kommando"), ("kurs", "Kurs")],
        1626: [("beschlagnahme", "beschlag-¦nahme"), ("Behandlungder BesakungundderFahrgäste", "Behandlung_der Besatzung_und_der_Fahrgäste"), ("auf gebrachten", "auf- gebrachten"), ("Wert des Fahr", "Wert des Fahr-"), ("fie", "sie")],
        1627: [("Lage", "Tage"), ("68.", "68"),
               ("30. September 1909", "30. September 1909", (1815, 1975, 1561, 1607)), ("3. August 1914", "/_3. August 1914", (1985, 2163, 1561, 1607))]},
    "notices/prisengo": {
        1628: [("11. Aufbau", "II. Aufbau"), ("1. Prisengerichte", "I. Prisengerichte"), ("find", "sind")],
        1629: [("1. Das", "I. Das"), ("fommandos", "kommandos"), ("[", "·")],
        1630: [("Bevollmächlich", "Bevollmäch-¦lich"), ("frist und", "frist- und"), ("Wieder", "Wieder-")],
        1631: [("•", "·"), ("ihren An", "ihren An-"), ("Verhinderungs", "Verhinderungs-"), ("der .", "der ·")],
        1632: [("guläffig", "zulässig")]},
}


def address(file: str) -> str:
    return file if file.startswith("https://") else MEDIA + file


def page_link(file: str, page: int) -> str:
    """The page for the reader: a volume of the Archive is up to 190 MB, so its viewer is linked, which counts from 0."""
    if file.startswith(IA[:40]):
        return f"{file.replace('/download/', '/details/').removesuffix('_text.pdf')}/page/n{page - 1}/mode/1up"
    return f"{address(file)}#page={page}"


def download(file: str) -> Path:
    if file.startswith(IA[:40]):
        path = RAW / f"rgbl1_{re.search(r'(\d{4})_text', file)[1]}.pdf"
    else:
        path = RAW / (f"gvbl-he-{'-'.join(file.split('/')[-2:])}" if file.startswith(HE) else file.rsplit("/", 1)[1])
    if not path.exists():
        RAW.mkdir(parents=True, exist_ok=True)
        with urllib.request.urlopen(urllib.request.Request(address(file), headers={"User-Agent": "Mozilla/5.0 (X11; Linux x86_64)"}), timeout=300) as answer:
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


REICH_HEAD = re.compile(r"[-–—. \d]+$|(?:\d+ )?(?:\w+blatt|Nr\. ?\d+)\W{0,4}(?:Jahrgang|Tag der Ausgabe).*")
REICH_FOOT = re.compile(r"[-–—. \d]+$|Reichs-? ?[Gg]ese\w{1,3}bl\. ?19\d\d.*|Ausgegeben zu Berlin\b.*|\(?Vierzehnter Tag nach Ablauf.*|Herausgegeben vom Reichsministerium.*")


def reich(items: list, dropped: list[str]) -> list:
    """The Reich Law Gazette: the head of the page, its number, the number of the sheet and the day of issue at its foot."""
    leaves: dict[int, list] = {}
    reach: dict[int, tuple] = {}
    for x in items:
        if isinstance(x, Line):
            a, b = reach.get(x.page, (x.x0, x.x1))
            reach[x.page] = min(a, x.x0), max(b, x.x1)
    for x in items:
        if isinstance(x, Line):
            a, b = reach[x.page]
            if x.right and not x.bold and x.x1 - x.x0 > 0.8 * (b - a):
                x.centre = False  # the first line of a paragraph, set in
            leaves.setdefault(x.leaf, []).append(x)
    gone = set()
    for lines in leaves.values():
        lines.sort(key=lambda x: x.top)
        gone |= {id(x) for x in lines[:2] if REICH_HEAD.match(x.text.strip())}
        for x in lines[-5:]:
            if REICH_FOOT.match(x.text.strip()):
                gone.add(id(x))
        if price := next((x for x in lines if x.text.strip().startswith("Das Reichsgesetzblatt erscheint")), None):
            gone |= {id(x) for x in lines if x.top >= price.top}  # who publishes it and what it costs, to the end of the page
    dropped += [x.text.strip() for x in items if id(x) in gone]
    items = [x for x in items if id(x) not in gone]
    if len(items) > 1 and isinstance(items[1], Line) and items[1].bold and items[1].centre and items[1].text[:1].islower():
        items[0].bold = items[0].centre = True  # the first line of a title of two
    for before, x in zip(items, items[1:]):  # the line of a title that is as wide as the page
        if isinstance(x, Line) and isinstance(before, Line) and before.centre and before.bold and x.bold and x.text[:1].islower() and x.x1 - x.x0 > before.x1 - before.x0:
            x.centre = True
    for x in items:
        if isinstance(x, Line) and re.fullmatch(r"Vom \d+\..*", x.text.strip()):
            x.bold = x.centre = False
        elif isinstance(x, Line) and re.fullmatch(r"[AB]\. [A-ZÄÖÜ][^.;,]{5,80}|(?:§|Artikel) ?\d+ ?[a-z]?|Artikel I+|[IVX]+\.|\w+ter Abschnitt|Abschnitt [A-Z]", x.text.strip()):
            x.bold = x.centre = True
        elif isinstance(x, Line) and not x.centre:
            x.bold = False  # no word within a sentence is printed bold
            for run in x.runs:
                run.kind = "text" if run.kind == "b" else run.kind
    at = next((i for i, x in enumerate(items) if isinstance(x, Line) and x.text.strip() == "Inhaltsverzeichnis"), None)
    if at is not None:  # every entry is a line of its own
        left = 0
        for x in items[at:]:
            if x.x1 - x.x0 > 250:
                x.fresh = True
                break
            if re.fullmatch(r"\w+ter Abschnitt", x.text.strip()):
                left = x.x0
            x.bold = x.centre = x.wide_gap = False
            for run in x.runs:
                run.kind = "text" if run.kind == "b" else run.kind
            x.gap, x.fresh = 0, not 19 < x.x0 - left < 30 or x.text.strip() == "Artikel"  # a line that runs on is set in further
    notes = [x for x in items if isinstance(x, Line) and x.text.strip().startswith("*)")]
    items = [x for x in items if not any(x is n for n in notes)] + notes  # a note of one line at the foot of the page
    for i, x in enumerate(items):  # the place and the day below both columns stand on the left
        if isinstance(x, Line) and re.match(r"Berlin, den \d", x.text.strip()):
            above = [y for y in items[i + 1:] if y.leaf == x.leaf and y.top < x.top]
            if above:
                x.x0 = min(y.x0 for y in items if isinstance(y, Line) and y.leaf == x.leaf)
                return items[:i] + above + [x] + [y for y in items[i + 1:] if not any(y is k for k in above)]
    return items


def convert(ident: str) -> tuple[str, list[str], ScanReader, list]:
    file, first, last, begin, end, *_ = TEXTS[ident]
    numbers = list(range(first, last + 1))
    reader = ScanReader(download(file), numbers, tables=ident != "regulations/intwarenbez_bkv", old=file.startswith(IA[:40]), seen=SEEN.get(ident))  # tariff() reads that one
    errors = [n for n in reader.notes if not (file.startswith(IA[:40]) and "Einbanddecken" in n)]  # the publisher's own notice, after the text
    printed = letters("".join(w[0] for sheet in reader.sheets for w in sheet.words))
    whole = letters("".join(map(_text, reader.items)) + "".join(reader.dropped))
    if whole != printed:
        errors.append(f"letters lost {dict((printed - whole).most_common(9))}, added {dict((whole - printed).most_common(9))}")
    at = start(reader.items, begin)
    if file.startswith((HE, IA[:40])) and at is not None:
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
    if file.startswith(IA[:40]):
        doubts = across  # every doubtful word of these texts was compared with the picture of its place; see SEEN
    reader.dropped = []
    before = letters("".join(map(_text, reader.items)))
    doubts += reader.tariff(download(file))
    dashes = lambda count: Counter({k: n for k, n in count.items() if k not in "–—·•"})  # tariff() counts them itself
    if TEXTS[ident][0].startswith((BY, HE)):
        even(reader.items)
    if file.startswith(HE):
        reader.items = hessian(reader.items, reader.dropped)
    if file.startswith(IA[:40]):
        reader.items = reich(reader.items, reader.dropped)
        signed = next((i for i, x in enumerate(reader.items) if isinstance(x, Line) and re.fullmatch(r"\w+, den \d+\. \w+ \d{4}\.", x.text.strip())), len(reader.items))
        for x in reader.items[signed:]:  # who signed is no heading
            x.bold = x.centre = False
            x.fresh = True
    nodes = wrap(reader.nodes())
    if file.startswith(IA[:40]):  # a heading of two lines
        for i in range(len(nodes) - 1, 0, -1):
            a, b = nodes[i - 1], nodes[i]
            if a.kind == b.kind == "heading" and a.title and b.title and not a.children and re.match(r"[a-zäöü]", flatten(b.title)):
                a.title, a.children = [*a.title, Run(" "), *b.title], b.children
                del nodes[i]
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
            fill((*ident.split("/"), *[None] * 5, cited, name + (" (Scan des Internet Archive)" if file.startswith(IA[:40]) else ""), page_link(file, first)), body)
            mark(ident, [(n - first, w, a) for n, w, a in doubts], int(cited.rsplit(" ", 1)[1]))
    print(f"{len(todo) - bad} of {len(todo)} passed")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
