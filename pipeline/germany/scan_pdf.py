"""Scanned pages of the Bundesgesetzblatt as the reader of digital PDFs wants them. Needs pdftoppm, numpy, Pillow, pdfplumber.

Google Vision (common/vision.py) gives words and where they stand. Here they become characters on a page, so that columns,
languages, headings and items are found by the rules of gazette_pdf.py. Whether a word is bold is measured in the picture.

The text layer in these PDFs is a second, weaker reading of the same scan. Where Vision has a word that no other text knows,
and the text layer has a known word in that place that differs by a letter or two, the second reading is taken ("dic" -> "die").
Nothing else is corrected, but signs that stand for no other letter in German print are written as such: "$ 3" -> "§ 3" and
a capital ẞ inside a word -> ß. `doubts` lists the words that neither the text layer nor the other texts confirm.
"""
from __future__ import annotations

import gzip
import html
import json
import re
import subprocess
import tempfile
import unicodedata
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from difflib import SequenceMatcher
from functools import lru_cache
from pathlib import Path
from types import SimpleNamespace
from statistics import median

import numpy as np
import pdfplumber
from PIL import Image

from common.vision import Budget, LONG_SIDE, read_pdf
from common.law_model import Node, Run, flatten
from germany.archive import BLANK  # noqa: E402
from germany.gazette_pdf import MARK, Line, Reader, _edges, _join, _lines, _runs

ROOT = Path(__file__).resolve().parents[2]
KEPT = ROOT / "data/ocr/germany"  # on the branch ocr-germany
PAGES = 65_000  # what the user has agreed to: $97.50
# The words of the imprint, as they stand in 600 issues of 1951 to 1998 (also divided, and as they are misread often).
IMPRINT_WORDS = set("""
abbestellungen abonne abonnements abonnementsbestellungen ange angefan angefangene angewandte anlageband anlagebandes anordnun
anordnungen auch ausgabe ausgaben ausgegeben barungen bedeutung beim bekannt bekanntmachungen bereits bestel bestellungen betrages
betragt beträgt bezahlt bezogen bezug bezugs bezugsbedingungen bezugspreis bgbl blatt bonn bundes bundesanzeiger bundesdruckerei
bundesgesetz bundesgesetzblatt bundesgesetzblätter bundesminister bundesministerium bundesrecht bundesrechts damit dazu
desanzeiger deutsche dezember dieser drei druck durch durchsetzung einzelstücke entgelt enthalten enthält erlassenen erscheint
erschienene erschienener fertigung festgestellte fortgeltend fortlaufend gebühr gegen gehörenden gene geordnet gesetzblatt
gesetzblätter gesetze gesetzes gilt girokonto gmbh grund halbjahrlich halbjährlich herausgeber herausgegeben ihrer inkraftsetzung
issn jahres jahrgang januar jeden juli justiz kann kanntmachungen koln konto kosten köln können laufender licht lichungen
lieferung lungen machungen mehrwertsteuer ment mentsbestellungen müssen nach nachnahme nicht nung oder ohne oktober porto
portokosten post postabonnement postanschrift postfach postgirokonto postscheck postscheckkonto postvertriebestück
postvertriebsstück preis rechnung rechtsvor rechtsvorschrif rechtsvorschriften reihenfolge sachgebieten sammlung sandkosten satz
scheckkonto schriften seiten setzung sind sonstige soweit sowie spätestens stehende steuer steuersatz teil teilen teill telefax
telefon tell verein vereinbarungen verkündet verlag verlagages verlags verlagsabonne verlagsabonnement verlagsges verordnungen
verpackungsspesen versand versandgebühr versandkosten verträge veröffent veröffentlichen veröffentlicht veröffentlichungen voraus
vorausrech vorausrechnung vorausredinung voraustechnung voreinsendung vorliegen völkerrechtliche wandte werden wesentlicher wird
worden zeitlicher zolitarifvorschriften zolltarifverordnungen zolltarifvorschriften zusammenhang zusammenhängende zuzüglich
zweigbetrieb zweigniederlassung öffentlicht über übereinkünfte
""".split())
PRINTER = re.compile(r"\W*Bundesanzeiger Verlags.{0,20}Postfach .{0,30}$|\W*Postvertriebsst.ck\b.{0,40}$")
IMPRINT = re.compile(r"Herausgeber(?:\s?[:.]| Der Bundesminister| D\b)|Herausgegeben vom Bundesminister|Das Bundesgesetzblatt erscheint")
# Issues in whose imprint the words are read so badly that they look like text; each was compared with the picture of the page.
SEEN = {"bgbl2_1967_23", "bgbl2_1969_36", "bgbl2_1969_47", "bgbl2_1970_59", "bgbl2_1975_17", "bgbl2_1975_20", "bgbl2_1975_22", "bgbl2_1980_14"}
# Its signs are small and thin, so "II" is read as "11", "III", "ii" or "!!", and a dash as a letter.
HEAD = re.compile(r"(?:\W?\d+\W{0,4})?Bundesgesetzblatt\W{0,3}Jahrgang\W{0,2}\d{4}(?:\W{0,3}Teil\W{0,2}\S{0,4})?(?:\s*Nr\. ?\d+.*)?(?:\W{0,3}\d{1,5})?\W{0,3}$"
                  r"|(?:\d+\W{0,3})?Nr\W{0,3}\d+\W.{0,10}?Tag der Ausgabe.*|\d{1,4}$|Bundesgesetzblatt$|Teil II?$"
                  r"|(?:Das )?Bundesgesetzblatt im Internet: ?www\..*|(?:Verlag )?www\.bundesanzeiger\.de$"
                  r"|(?:\d+\s*)?Bayerisches Gesetz- und Verordnungsblatt Nr\. ?\d+/\d{4}(?:\s*\d+)?$")

RUNNING = re.compile(r"\W?\d[\d ,]*\W{0,4}Bundesgesetzblatt\W{0,3}Jahrgang\W{0,2}\d{4}\W{0,3}Teil.{0,9}$|.{0,24}?Tag der Ausgabe\W{0,3}Bonn.{0,40}$")  # also where it stands lower, or its number was misread
NOTICE = re.compile(r"Mitteilung an unsere Bezieher$|An alle Bezieher des Bundesgesetzblattes$|ORDNER$|Sofort lieferbar:$|(?:Bundesgesetzblatt-)?Einbanddecken (?:für )?(?:den )?(?:Jahrgang )?\d{4}$", re.I)  # of the publisher, to the end of the page
LEFT = re.compile(r"Vorausrechnung|Versandgeb.hr 0|Das Bundesges\w+blatt erscheint|Ausgaben sind zu richten an|unsere Bezieher|Einbanddecke")


BUDGET = Budget(KEPT / "pages-used.txt", PAGES)  # safe for threads, not for two processes at once


def read_page(pdf: Path, n: int) -> Path:
    """The kept answer of Vision for a page; only a page without one is paid for."""
    kept = KEPT / f"{pdf.stem}-p{n:03}.json.gz"
    if not kept.exists():
        KEPT.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory() as folder:
            one = Path(folder) / "page.pdf"
            subprocess.run(["pdfseparate", "-f", str(n), "-l", str(n), pdf, one], check=True, capture_output=True)
            read_pdf(one, kept, BUDGET, ["de"])
    return kept


def answers(pdf: Path, numbers: list[int]) -> list[dict]:
    with ThreadPoolExecutor(8) as pool:
        return [json.loads(gzip.decompress(kept.read_bytes()))[0] for kept in pool.map(lambda n: read_page(pdf, n), numbers)]


def _size(pdf: Path, n: int) -> tuple[float, float]:
    said = subprocess.run(["pdfinfo", "-f", str(n), "-l", str(n), pdf], check=True, capture_output=True, text=True).stdout
    return tuple(map(float, re.search(r"size:\s+([\d.]+) x ([\d.]+)", said).groups()))


def picture(pdf: Path, n: int) -> np.ndarray:
    with tempfile.TemporaryDirectory() as folder:
        subprocess.run(["pdftoppm", "-gray", "-singlefile", "-f", str(n), "-l", str(n), "-scale-to", str(LONG_SIDE), pdf, f"{folder}/p"], check=True, capture_output=True)
        return np.asarray(Image.open(f"{folder}/p.pgm")) < 140


def stroke(ink: np.ndarray) -> float:
    """How thick the strokes are: ink divided by its edge."""
    if ink.size == 0 or ink.sum() < 30:
        return 0.0
    edge = (ink[:, 1:] != ink[:, :-1]).sum() + 1
    return 2 * ink.sum() / edge


def baseline(ink: np.ndarray, w: list) -> float:
    """The line the letters stand on: below it the ink ends all at once, but for the tails of g, p, q, y."""
    rows = ink[w[2]:w[4] + 4, w[1]:w[3]].sum(axis=1).astype(int)
    if len(rows) < 10:
        return w[4]
    half = len(rows) // 2
    return w[2] + half + int(np.argmax(rows[half:-2] - rows[half + 2:])) + 2


@lru_cache(1)
def frequency() -> Counter:
    """In how many of the texts that were not read from scans a word stands."""
    seen = Counter()
    for folder in ("laws", "regulations", "notices", "treaties", "guidelines"):
        for path in (ROOT / folder / "germany").glob("*.md"):
            text = path.read_text(encoding="utf-8")
            if "\nrecognised: true" in text[:3000]:
                text = re.search(r"^title: .*$", text, re.M)[0]  # it does not come from the scan
            seen.update(set(re.findall(r"[^\W\d_]+", text)))
    return seen


@lru_cache(1)
def vocabulary() -> frozenset[str]:
    """The words that stand in two or more of them."""
    return frozenset(x for x, n in frequency().items() if n > 1)


def plain(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", text) if not unicodedata.combining(c))


def known(word: str) -> bool:
    parts = re.findall(r"[^\W\d_]+", word)
    v = vocabulary()
    return bool(parts) and all(x in v or x[0].isupper() and x[0] + x[1:].lower() in v or x.lower() in v and x[0].isupper() for x in parts)


def second(pdf: Path, n: int) -> list[tuple]:
    """The words of the text layer and where they stand, in points."""
    text = subprocess.run(["pdftotext", "-f", str(n), "-l", str(n), "-bbox", pdf, "-"], check=True, capture_output=True).stdout.decode("utf-8", "replace")
    return [(html.unescape(m[5]), *(float(m[k]) for k in range(1, 5))) for m in re.finditer(r'<word xMin="([\d.-]+)" yMin="([\d.-]+)" xMax="([\d.-]+)" yMax="([\d.-]+)">(.*?)</word>', text)]


def upright(read: dict, ink: np.ndarray, width: float, height: float, layer: list[tuple]) -> tuple:
    """A page that is printed sideways, turned. Its head stands upright above most of these pages: it is left out."""
    turn, w, h = read["turn"], read["w"], read["h"]
    lies = lambda x: len(x[0]) > 2 and x[3] - x[1] > x[4] - x[2]
    head = [x for x in read["words"] if turn != 180 and x[2] < 0.09 * h and (lies(x) or len(x[0]) < 5 and x[4] - x[2] < 0.02 * h)]
    head = head if re.search(r"Bundesgesetzblatt|Tag der Ausgabe|ausgegeben zu", " ".join(x[0] for x in head)) else []

    def box(x0, y0, x1, y1, w, h):
        return (y0, w - x1, y1, w - x0) if turn == 90 else (h - y1, x0, h - y0, x1) if turn == 270 else (w - x1, h - y1, w - x0, h - y0)
    words = [[x[0], *box(*x[1:5], w, h), *x[5:]] for x in read["words"] if not any(x is y for y in head)]
    layer = [(x[0], *box(*x[1:5], width, height)) for x in layer]
    ink = np.ascontiguousarray(np.rot90(ink, {90: 1, 180: 2, 270: -1}[turn]))
    if turn != 180:
        w, h, width, height = h, w, height, width
    read = {**read, "w": w, "h": h, "words": words}
    return read, ink, width, height, layer


def drawings(ink: np.ndarray, words: list, lines: list[tuple]) -> list[tuple]:
    """Maps, plans and formulas: where much ink lies together that is no word and no line of a table. In pixels."""
    rest = ink.copy()
    for x0, y0, x1, y1 in lines:
        for k in range(y0, y1, 60):
            x = int(x0 + (x1 - x0) * (k - y0) / max(y1 - y0, 1))
            rest[k:k + 60, max(x - 9, 0):x + 10] = False
    for w in words:
        rest[max(0, w[2] - 6):w[4] + 8, max(0, w[1] - 6):w[3] + 6] = False
    cell = 30
    h, b = rest.shape[0] // cell, rest.shape[1] // cell
    share = rest[:h * cell, :b * cell].reshape(h, cell, b, cell).mean(axis=(1, 3))
    share[:3], share[-3:], share[:, :3], share[:, -3:] = 0, 0, 0, 0  # the shadow at the edges of the scan
    open_cells, out = set(zip(*np.nonzero(share > 0.03))), []
    while open_cells:
        heap = [open_cells.pop()]
        group = list(heap)
        while heap:
            y, x = heap.pop()
            for near in ((y + i, x + k) for i in (-1, 0, 1) for k in (-1, 0, 1)):
                if near in open_cells:
                    open_cells.remove(near)
                    heap.append(near)
                    group.append(near)
        ys, xs = [g[0] for g in group], [g[1] for g in group]
        tall, wide = max(ys) - min(ys) + 1, max(xs) - min(xs) + 1
        if min(tall, wide) >= 5 and len(group) >= 0.25 * tall * wide:
            out.append((min(xs) * cell, min(ys) * cell, (max(xs) + 1) * cell, (max(ys) + 1) * cell))
    return out


def ruled(ink: np.ndarray, least: int, step: int = 60) -> list[tuple[int, int, int, int]]:
    """Vertical lines as (x, y, x, y) of their ends, in pixels: ink without a break over at least so many strips of the picture.
    A line may lean, as the page does. Letters leave white between one line of text and the next."""
    thick = ink | np.roll(ink, 1, axis=1) | np.roll(ink, -1, axis=1)
    open_ones, out = [], []
    for k in range(ink.shape[0] // step):
        hits = np.flatnonzero(thick[k * step:(k + 1) * step].mean(axis=0) > 0.88)
        groups = np.split(hits, np.flatnonzero(np.diff(hits) > 3) + 1) if len(hits) else []
        places = [int(g.mean()) for g in groups if len(g) < 14]  # broader is a shadow or a picture
        for x in places:
            line = next((r for r in open_ones if abs(r[2] - x) <= 5 and k - r[3] <= 2), None)
            if line:
                line[2], line[3] = x, k
            else:
                open_ones.append([x, k, x, k])
        out += [r for r in open_ones if k - r[3] > 2]
        open_ones = [r for r in open_ones if k - r[3] <= 2]
    lines = []
    for x0, a, x1, b in out + open_ones:
        if b - a + 1 < least:
            continue
        top, bottom = a * step, (b + 1) * step
        while top > 0 and thick[max(top - 4, 0):top, x0 - 2:x0 + 3].any():
            top -= 4
        while bottom < ink.shape[0] and thick[bottom:bottom + 4, x1 - 2:x1 + 3].any():
            bottom += 4
        lines.append((x0, top, x1, bottom))
    return lines


class Grid:
    """A ruled table, as gazette_pdf asks for it. Its lines are found in the picture. Most tables of the gazette have lines
    between the columns only: there a new row begins below a white band that goes through all columns."""
    def __init__(self, cells: list[tuple]):
        self.cells = cells
        self.bbox = (min(c[0] for c in cells), min(c[1] for c in cells), max(c[2] for c in cells), max(c[3] for c in cells))
        rows: dict[float, list] = {}
        for c in cells:
            rows.setdefault(c[1], []).append(c)
        self.rows = [SimpleNamespace(cells=r) for r in rows.values()]


def grids(upright: list[tuple], level: list[tuple], chars: list[dict]) -> list[Grid]:
    out = []
    level = sorted(level, key=lambda r: r[1])
    free = list(upright)
    while free:
        ups, flats = [free.pop()], []
        while True:  # what touches each other is one table
            more = [h for h in level if h not in flats and any(h[0] - 6 <= u[0] <= h[2] + 6 and u[1] - 6 <= h[1] <= u[3] + 6 for u in ups)]
            flats += more
            also = [u for u in free if any(h[0] - 6 <= u[0] <= h[2] + 6 and u[1] - 6 <= h[1] <= u[3] + 6 for h in flats)]
            ups += also
            free = [u for u in free if u not in also]
            if not more and not also:
                break
        if len(ups) < 2 or len(flats) < 2:
            continue
        left, right = min([h[0] for h in flats] + [u[0] for u in ups]), max([h[2] for h in flats] + [u[0] for u in ups])
        whole = [h[1] for h in flats if h[2] - h[0] > 0.9 * (right - left)]
        if not whole or right - left < 150:
            continue
        ys = _edges(whole + [min(u[1] for u in ups), max(u[3] for u in ups)])
        cells = []
        for top, bottom in zip(ys, ys[1:]):
            xs = _edges([left, right] + [u[0] for u in ups if min(u[3], bottom) - max(u[1], top) > 0.7 * (bottom - top)])
            inside = sorted((c["top"], c["bottom"], c["size"]) for c in chars if c["text"].strip() and left <= (c["x0"] + c["x1"]) / 2 <= right and top <= (c["top"] + c["bottom"]) / 2 < bottom)
            cuts, low = [top], None
            for a, b, size in inside:
                if low is not None and a - low > 0.42 * size:
                    cuts.append((a + low) / 2)
                low = b if low is None else max(low, b)
            cuts.append(bottom)
            cells += [(x0, y0, x1, y1) for y0, y1 in zip(cuts, cuts[1:]) for x0, x1 in zip(xs, xs[1:])]
        if max(len({c[0] for c in cells if c[1] == y}) for y in {c[1] for c in cells}) > 1:
            out.append(Grid(cells))
    return out


MIXED = {(a, b) for a, b in (x.split(">") for x in "f>s c>e ß>tz z>tz h>tz ħ>tz ķ>tz j>tz c>t ch>tz N>R Sch>Zeh n>u u>n".split())}  # black letter: what Vision takes for what


LOOK_ALIKES = [x.split(">") for x in "f>s f>k s>f B>V V>B N>R R>N S>Z z>tz ß>tz g>tz y>tz c>e e>c n>u u>n t>k k>t A>Ä O>Ö U>Ü h>tz J>I b>h h>b tz>ß m>w".split()]


def look_alikes(word: str) -> set[str]:
    """The word with one or two letters exchanged for those that look alike in black letter."""
    def once(t: str) -> set[str]:
        return {t[:m.start()] + b + t[m.end():] for a, b in LOOK_ALIKES for m in re.finditer(a, t)}
    one = once(word)
    return one | {x for t in one for x in once(t)} - {word}


class Page:
    """What gazette_pdf.Reader asks of a page of pdfplumber."""
    def __init__(self, read: dict, ink: np.ndarray, width: float, height: float, layer: list[tuple] = (), old: bool = False, seen: list[tuple[str, str]] = ()):
        self.width, self.height, self.old = width, height, old
        self.words = [[clean(w[0]), *w[1:]] for w in read["words"]]
        if old:  # black letter: the long s is an s
            layer = [(clean(x[0].replace("ſ", "s").replace("⸗", "-")), *x[1:]) for x in layer]
            for w in self.words:
                w[0] = w[0].replace("ſ", "s").replace("⸗", "-")
                w[0] = re.sub(r"^J(?=[mn])", "I", w[0])  # one letter for both
            for a, b in zip(self.words, self.words[1:]):
                if b[0] == "|":
                    a[6] = "\n"
            self.words = [w for w in self.words if w[0] != "|"]  # the rule between the columns
            for a, b in zip(self.words, self.words[1:]):
                if a[6] == "" and (a[0][-1:].isalnum() and b[0][:1] == "„" or re.search(r"[a-zäöüß],?$", a[0]) and b[0][:1].isalpha()):
                    a[6] = " "  # lines are filled with narrow spaces
                if re.fullmatch(r"\.\.+", b[0]) and a[6] == "":
                    b[0] = "."
                if a[0] == "&" and re.match(r"\d", b[0]):
                    a[0] = "§"
                if len(a[0]) in (2, 3) and a[0][0].isupper() and b[0].startswith(a[0][1:]) and a[4] - a[2] > 1.4 * (b[4] - b[2]):
                    a[0], a[6] = a[0][0], ""  # an ornate initial: "Di" beside "ie"
        for a, b, c in zip(self.words, self.words[1:], self.words[2:]):
            if b[0] in ("-", "¬") and b[6] == "\n" and a[6] == "" and a[0][-1:].isalpha() and c[0][:1].islower():
                a[6], b[0] = "-", ""  # a divided word whose hyphen Vision counts as a word
        self.words = [w for w in self.words if w[0]]
        for a, b in zip(self.words, self.words[1:]):
            if (old or not layer) and a[6] == "\n" and re.search(r"[a-zäöüß]-$", a[0]) and b[0][:1].islower() and b[0] not in ("und", "oder", "bzw", "bis", "sowie"):
                a[0], a[6] = a[0][:-1], "-"  # without a text layer nothing else says that the word goes on
        for a, b in zip(self.words, self.words[1:]):
            if a[0] == "Teil" and b[0] in ("|", "l"):
                b[0] = "I"
        for a, b in zip(self.words, self.words[1:]):
            if a[6] == " " and re.fullmatch(r"[.,;:)!?]+", b[0]) and b[1] - a[3] < 0.5 * (a[4] - a[2]):
                a[6] = ""  # Vision's own space: none is printed before these signs
        self.margin = self._turned_head() if width > height else []  # these words are gone before the letters are counted
        scale = width / (read["w"] or 1)  # a blank page has no size
        down, across = ruled(ink, 3), ruled(ink.T, 12)
        flat = ink.T.copy()
        for x0, y0, x1, y1 in across:
            for k in range(y0, y1, 60):
                x = int(x0 + (x1 - x0) * (k - y0) / max(y1 - y0, 1))
                flat[k:k + 60, max(x - 9, 0):x + 10] = False
        found = drawings(flat.T, self.words, down)
        self.images = [{"x0": a * scale, "top": b * scale, "x1": c * scale, "bottom": d * scale, "width": (c - a) * scale, "height": (d - b) * scale} for a, b, c, d in found]
        self.unsure: dict[int, int] = {}  # which words belong to which doubt
        self.changed: list[tuple[str, str]] = []
        self.doubts: list[tuple[str, str]] = []  # (the word, the words around it)
        self.marks: list[tuple[str, str, str]] = []  # black letter: (a word, the signs after it, those of the text layer)
        for a, b in zip(self.words, self.words[1:] if old else []):
            if a[6] == " " and -10 < b[1] - a[3] < 12:
                a[3] = max(a[1] + 1, b[1] - 12)  # a narrow space is one too
        right = self._right(down, scale) if old else set()
        self._compare(layer, scale)
        self.words = [w for w in self.words if w[0]]
        self._seen(seen, right)
        lines, line = [], []
        for w in self.words:
            line.append(w)
            if w[6] in ("\n", "-"):
                lines.append(line)
                line = []
        lines += [line] if line else []
        # Names on a map belong to the picture, which is left out.
        self.on_pictures = [x for x in lines if len(x) <= 4 and any(a < (x[0][1] + x[-1][3]) / 2 < c and b < (x[0][2] + x[0][4]) / 2 < d for a, b, c, d in found)]
        whole = bool(read.get("turn")) and sum((c - a) * (d - b) for a, b, c, d in found) > 0.3 * ink.size
        if whole:  # a map that was turned to fill the page
            self.on_pictures = lines
            self.images = [{"x0": 60, "top": 161, "x1": width, "bottom": height, "width": width - 60, "height": height - 161}]  # it counts as one
        lines = [x for x in lines if x not in self.on_pictures]
        self.slope = self._slope(lines, ink)
        sizes = [median(w[4] - w[2] for w in x) for x in lines for _ in x]
        usual = median(sizes) if sizes else 30
        letter = median(sum(w[3] - w[1] for w in x) / sum(len(w[0]) for w in x) for x in lines if sum(len(w[0]) for w in x) > 20) if any(sum(len(w[0]) for w in x) > 20 for x in lines) else 0.5 * usual
        weight = [stroke(ink[w[2]:w[4], w[1]:w[3]]) for w in self.words if len(w[0]) > 2]
        usual_weight = median([x for x in weight if x] or [1])
        # The type size from the distance of the lines, which is steadier than the height of the frames.
        steps = [b[0][2] - a[0][2] for a, b in zip(lines, lines[1:]) if abs(b[0][1] - a[0][1]) < 3 * usual and 0.9 * usual < b[0][2] - a[0][2] < 1.8 * usual]
        height = median(steps) / 1.18 if len(steps) > 8 else usual / 0.95
        self.weights = []
        self.chars = []
        for x in lines:
            size = median(w[4] - w[2] for w in x)
            letters = sum(len(w[0]) for w in x)
            broad = sum(w[3] - w[1] for w in x) / letters / letter  # the width of a letter against the usual one
            # The frame is lower where no letter goes below the line; small print has narrow letters too.
            if (size / usual < 1.2 or size / usual < 1.35 and broad < 1.12) and not (size / usual < 0.9 and broad < 0.88 and letters > 12):
                size = usual
            points = round(size / usual * height * scale, 1)
            long = [w for w in x if len(w[0]) > 2] or x
            thick = median(stroke(ink[w[2]:w[4], w[1]:w[3]]) for w in long) / (usual_weight * (size / usual))
            self.weights.append((round(float(thick), 2), round(size / usual, 2), round(broad, 2), " ".join(w[0] for w in x)[:40]))
            bold = thick > (1.5 if broad > 1.35 else 1.25)  # letters that are spaced out look thicker than they are
            # Letters stand on the line; a frame reaches a fifth of the type size below it.
            base = median(baseline(ink, w) - self.slope * (w[1] + w[3]) / 2 for w in long) + 0.22 * size
            for k, w in enumerate(x):
                if k and x[k - 1][6] == "" and 0 < w[1] - x[k - 1][3] < 0.6 * size:
                    w[1] = x[k - 1][3]  # Vision saw no space there
                bottom = base * scale if abs(w[4] - self.slope * (w[1] + w[3]) / 2 - base) < 0.5 * size else w[4] * scale
                text = w[0] + ("-" if w[6] == "-" else "")
                step = (w[3] - w[1]) / len(text)
                lean = self.slope * w[4]  # a page that lies askew: its margins lean by as much as its lines
                font = "Scan-Bold" if bold else "Scan"
                for k, c in enumerate(text):
                    self._add(c, (w[1] + lean + k * step) * scale, (w[1] + lean + (k + 1) * step) * scale, bottom, points, font, self.unsure.get(id(w)), lean * scale)
                    self.chars[-1].update(word=id(w), reach=(w[3] - w[1]) * scale)
                if w[6] == " ":
                    self._add(" ", (w[3] + lean) * scale, (w[3] + lean) * scale + 0.2 * points, bottom, points, font, None, lean * scale)

        for c in self.chars:
            if c.get("word", -1) in right:
                on = True
            elif "word" in c:
                on = False
            if right and on:  # a space goes with the word before it
                c["x0"], c["x1"], c["page_x"] = c["x0"] + 15, c["x1"] + 15, c["page_x"] + 15
        place = lambda x, y: ((x + self.slope * y) * scale, (y - self.slope * x) * scale)
        upright = [(*place(a, b), *place(c, d)) for a, b, c, d in down]
        level = [(*place(b, a), *place(d, c)) for a, b, c, d in across]
        self.lines = upright + level
        self.grids = grids(upright, level, self.chars) if upright and level and not whole else []

    def crop(self, box: tuple, strict: bool = True) -> SimpleNamespace:
        inside = [c for c in self.chars if box[0] <= c["x0"] <= box[2] and box[1] <= c["top"] <= box[3]]
        return SimpleNamespace(extract_text=lambda: "\n".join(x.text for x in _lines(inside, 0)))

    def _turned_head(self) -> list[str]:
        """The head of a page that is printed sideways runs down in the margin: it is no part of the table beside it."""
        head = next((w for w in self.words if w[0].strip(",.:") in ("Bundesgesetzblatt", "Ausgabe") and w[4] - w[2] > 2 * (w[3] - w[1])), None)
        if not head:
            return []
        x0, x1 = head[1] - 0.6 * (head[3] - head[1]), head[3] + 0.6 * (head[3] - head[1])
        there = [w for w in self.words if x0 < w[1] and w[3] < x1]
        said = {w[0].strip(",.:") for w in there}
        if not ({"Bundesgesetzblatt", "Jahrgang", "Teil"} <= said or {"Tag", "Ausgabe", "Bonn"} <= said):
            return []
        self.words = [w for w in self.words if not any(w is t for t in there)]
        return [w[0] for w in sorted(there, key=lambda w: w[2])]

    def _right(self, down: list[tuple], scale: float) -> set[int]:
        """The Reich Law Gazette has a rule between its columns, and little white: the words on the right of it, which move on by 15 points."""
        rules: list[list[float]] = []
        for x0, y0, x1, y1 in sorted(((min(a, c), b, max(a, c), d) for a, b, c, d in down), key=lambda x: x[1]):
            if not 0.4 < (x0 + x1) / 2 * scale / self.width < 0.6:
                continue
            near = next((k for k in rules if abs((k[0] + k[2]) / 2 - (x0 + x1) / 2) < 40 and y0 - k[3] < 250), None)
            if near:
                near[0], near[2], near[3] = min(near[0], x0), max(near[2], x1), max(near[3], y1)
            else:
                rules.append([x0, y0, x1, y1])
        rules = [k for k in rules if k[3] - k[1] > 200]
        self.words = [w for k, w in enumerate(self.words) if not any(  # read twice
            v[0] == w[0] and min(v[3], w[3]) - max(v[1], w[1]) > 0.6 * (w[3] - w[1]) and min(v[4], w[4]) - max(v[2], w[2]) > 0.6 * (w[4] - w[2]) for v in self.words[max(k - 8, 0):k])]
        right = {id(w) for w in self.words for a, b, c, d in rules if b - 40 < (w[2] + w[4]) / 2 < d + 10 and (w[1] + w[3]) / 2 > (a + c) / 2}
        for a, b in zip(self.words, self.words[1:]):
            if (id(a) in right) != (id(b) in right):
                a[6] = "\n"
        return right

    def _black_letter(self, beside) -> None:
        """Hyphens and quotation marks that Vision missed or mistook, and words that differ from a known one only by letters that look alike."""
        often = frequency()
        for a, dot, b in zip(self.words, self.words[1:], self.words[2:]):
            if dot[0] in (".", ":", "·") and dot[6] == "\n" and a[6] == "" and b[0][:1].islower() and (m := re.search(r"[^\W\d_]+$", a[0])) \
                    and often[joined := m[0] + re.match(r"[^\W\d_]*", b[0])[0]] > 3:
                a[6], dot[0] = "-", ""  # the hyphen, read as a point
                self.changed.append((f"{a[0]}. {b[0]}", joined))
        self.words = [w for w in self.words if w[0]]
        for a, b in zip(self.words, self.words[1:]):
            if a[6] != "\n" or not b[0][:1].islower():
                continue
            left, right = re.search(r"([^\W\d_]+)([.:·]?)$", a[0]), re.match(r"[^\W\d_]+", b[0])[0]
            joined = left and left[1] + right
            if joined and often[joined] > 3 and (left[2] or not (known(left[1]) and known(right))):
                a[0], a[6] = a[0][:len(a[0]) - len(left[2])], "-"
                self.changed.append((f"{left[0]} {right}", joined))
        for w in self.words:
            if (m := re.fullmatch(r"([a-zäöüß]{3,})([A-ZÄÖÜ][a-zäöüß]{2,})", w[0])) and known(m[1]) and known(m[2]):
                w[0] = f"{m[1]} {m[2]}"  # lines are filled with narrow spaces
        for k, w in enumerate(self.words):
            fresh = not k or self.words[k - 1][6] != ""
            if w[0][-1:] in '"”' and w[0][:-1] or w[0] in ('"', "”") and not fresh:
                w[0] = w[0][:-1] + "“"
            elif w[0][:1] in '"”' and fresh:
                w[0] = "„" + w[0][1:]
            if fresh and w[0][0] not in "„,(" and re.match(r'(?:„|,,|")\w', beside([[w[0], w[1] - 12, *w[2:]]])) and re.match(r"\w", w[0]):
                self.marks.append((w[0], "", "„"))
            goes_on = w[6] == "-" and k + 1 < len(self.words)
            word = w[0] + (self.words[k + 1][0] if goes_on else "")
            if k and self.words[k - 1][6] == "-" or not re.fullmatch(r"[^\W\d_]{4,}", word) or often[word] > 1:
                continue
            both = beside([w]).strip(".,;:-„“\"()") == word  # then only the small dots on a capital letter can be missing
            found = {t for t in ({{"A": "Ä", "O": "Ö", "U": "Ü"}.get(word[0], word[0]) + word[1:]} - {word} if both else look_alikes(word)) if often[t] > 3}
            if len(found) == 1 and (better := found.pop()):
                cut = len(better) - len(word) + len(w[0])
                if not goes_on or better.endswith(self.words[k + 1][0]):
                    self.changed.append((word, better))
                    w[0] = better[:cut] if goes_on else better

    def _seen(self, places: list[tuple[str, str]], right: set[int]) -> None:
        """Places that were read again by eye on the picture of the page: as many words after as before. In them:
        "·" a speck, "a-" at the end of a line a hyphen that Vision missed, "a_b" two words set close, "a⁀" no space after it,
        "a¦b" the end of a line that Vision joined with the word beside it in the other column.
        A third value is the box (x0, x1, y0, y1) into which the words are moved: a fraction becomes one line."""
        for wrong, true, *box in places:
            a, b = wrong.split(), true.split()
            at = [i for i in range(len(self.words)) if [w[0] for w in self.words[i:i + len(a)]] == a]
            if len(at) != 1 or len(a) != len(b):
                raise ValueError(f"{len(at)} places for “{wrong}”")
            here = self.words[at[0]:at[0] + len(a)]
            for k, (w, new) in enumerate(zip(here, b)):
                self.unsure.pop(id(w), None)
                if "¦" in new:
                    first, after = new.split("¦")
                    x = w[1] + (w[3] - w[1]) * len(first) // len(new)
                    beside = [after, x + 12, *w[2:]]
                    right.discard(id(w))
                    right.add(id(beside))
                    for y in self.words[at[0] + k + 1:]:  # and the rest of that line
                        if y[1] < w[3] or abs(y[2] - w[2]) > 20:
                            break
                        right.add(id(y))
                        beside[6] = " "
                    self.words.insert(at[0] + k + 1, beside)
                    new, w[3], w[6] = first, x - 12, "\n"
                if new.endswith("-") and w[0] != new and (w[6] == "\n" or b[k + 1:] == ["·"] and here[-1][6] == "\n"):
                    new, w[6] = new[:-1], "-"
                elif new.endswith("-") and w[6] == "-":
                    new = new[:-1]
                if new.endswith("⁀"):
                    new, w[6] = new[:-1], ""
                w[0] = "" if new == "·" else new.replace("_", " ")
                if box:
                    x0, x1, y0, y1 = box[0]
                    w[1:5] = [x0 + (x1 - x0) * k // len(a), y0, x0 + (x1 - x0) * (k + 1) // len(a) - 8, y1]
            for before, w in zip(self.words, self.words[1:]):
                if not w[0] and before[6] in ("", " ") and w[6] in ("\n", "-"):
                    before[6] = w[6]
                elif not w[0] and before[6] == "":
                    before[6] = w[6]
            self.words = [w for w in self.words if w[0]]

    def _compare(self, layer: list[tuple], scale: float) -> None:
        """Every word of Vision beside what the text layer has in the same place."""
        rows: dict[int, list] = {}
        for x in layer:
            rows.setdefault(int((x[2] + x[4]) / 2 // 10), []).append(x)

        def beside(group: list) -> str:
            x0, x1 = group[0][1] * scale, group[-1][3] * scale
            y = (group[0][2] + group[0][4]) / 2 * scale
            tall = (group[0][4] - group[0][2]) * scale
            near = [w for k in range(int(y // 10) - 1, int(y // 10) + 2) for w in rows.get(k, ()) if abs((w[2] + w[4]) / 2 - y) < 0.5 * tall
                    and min(w[3], x1) - max(w[1], x0) > 0.5 * min(w[3] - w[1], x1 - x0)]
            return "".join(w[0] for w in sorted(near, key=lambda w: w[1]))

        if self.old:
            self._black_letter(beside)
        # What is printed without a space is one word; one that is divided at the end of the line has two parts.
        groups: list[list] = []
        for w in self.words:
            if groups and groups[-1][-1][6] == "":
                groups[-1].append(w)
            else:
                groups.append([w])
        for g in groups:  # "1)" where the text layer has "(1)"
            text = "".join(w[0] for w in g)
            if re.fullmatch(r"\d{1,2}\)", text) and beside([[*g[0][:1], g[0][1] - 14, *g[0][2:]], *g[1:]]) == f"({text}":
                g[0][0] = "(" + g[0][0]
        core = lambda t: re.sub(r"^\W+|\W+$", "", t)
        old, often = self.old, frequency()
        alike = lambda t: re.sub(r"tz|ß|z|h|c|j|f", "s", t.lower())  # what is mixed up in black letter
        i = 0
        while i < len(groups):
            g = groups[i]
            other = beside(g)
            if old and g[-1][6] in ("\n", " ") and re.search(r"[a-zäöüß][-¬\u00ad]$", other) and g[-1][0] in (".", ":", "·") and len(g) > 1:
                g[-2][6], g[-1][0] = "\n", ""  # the hyphen, read as a point
                g.pop()
            elif old and g[-1][6] == "\n" and re.search(r"[a-zäöüß][-¬\u00ad]$", other) and re.search(r"\w[.:]$", g[-1][0]):
                g[-1][0] = g[-1][0][:-1]
            if g[-1][6] == "\n" and i + 1 < len(groups) and re.search(r"[a-zäöüß][-¬\u00ad]$", other) and g[-1][0][-1].isalpha() \
                    and (old and beside(groups[i + 1])[:1].islower() or not known(core("".join(w[0] for w in g)) + " x")) and (old or groups[i + 1][0][0][0].islower()):
                if old:
                    groups[i + 1][0][0] = groups[i + 1][0][0][:1].lower() + groups[i + 1][0][0][1:]
                g[-1][6] = "-"  # the hyphen that only the text layer has
            pair = g[-1][6] == "-" and i + 1 < len(groups)
            parts = [g, groups[i + 1]] if pair else [g]
            i += len(parts)
            ours = [core("".join(w[0] for w in p)) for p in parts]
            theirs = [core(beside(p)) for p in parts]
            word = "".join(ours)
            if not re.search(r"\w", word):
                continue
            sure = min(w[5] for p in parts for w in p if re.search(r"\w", w[0]))
            for k, p in enumerate(parts if old else []):  # black letter: the text layer was made for it
                mine, other = [w for w in p if re.search(r"[^\W\d_]", w[0])], re.findall(r"[^\W\d_]+", theirs[k])
                if len(mine) != len(other) or ours[k] == theirs[k] or re.search(r"\d", ours[k] + theirs[k]):
                    continue
                for w, t in zip(mine, other):
                    a, whole = core(w[0]), lambda x: "".join([*ours[:k], x, *ours[k + 1:]]) if len(mine) == 1 else x
                    if a == t or not re.fullmatch(r"[^\W\d_]+", a) or t == plain(a) or SequenceMatcher(None, alike(a), alike(t), False).ratio() < 0.6:
                        continue
                    turns = {(x, y) for x, y in ((a[i1:i2], t[j1:j2]) for o, i1, i2, j1, j2 in SequenceMatcher(None, a, t, False).get_opcodes() if o != "equal")}
                    if alike(a) == alike(t) and not known(whole(a)) and known(whole(t)) or not known(whole(a)) and turns <= MIXED and (known(whole(t)) or not turns & {("u", "n"), ("n", "u")}) or often[whole(t)] > 20 * often[whole(a)] + 20:
                        self.changed.append((a, t))
                        w[0] = w[0].replace(a, t)
                ours[k] = core("".join(w[0] for w in p))
            word = "".join(ours)
            same = ours == theirs
            if old and same and (a := re.search(r"\W*$", "".join(w[0] for w in parts[-1]))[0]) != (b := re.search(r"\W*$", beside(parts[-1]))[0]) and re.sub(r"\W", "", a + b) == "" and {a, b} != {"“", '"'}:
                self.marks.append((word, a, b))
            if re.search(r"\d", word):
                doubt = not same and (sure < 90 or bool(re.sub(r"\D", "", "".join(theirs))) and re.sub(r"\D", "", "".join(theirs)) != re.sub(r"\D", "", word))
                if doubt and old and re.sub(r"\D", "", "".join(theirs)) == "8" + re.sub(r"\D", "", word):
                    doubt = False  # the sign § read as an 8
            else:
                doubt = not same and (not known(word) or sure < 60 and not old or old and known("".join(theirs)) and "".join(theirs) != plain(word))
                if doubt and not known(word):
                    for k, p in enumerate(parts):
                        read = [*ours[:k], theirs[k], *ours[k + 1:]]
                        close = SequenceMatcher(None, ours[k], theirs[k], False).ratio() if theirs[k] else 0
                        single = [w for w in p if re.search(r"\w", w[0])]
                        if len(single) == 1 and re.fullmatch(r"[^\W\d_]+", theirs[k]) and abs(len(theirs[k]) - len(ours[k])) < 2 and close >= 0.6 and known("".join(read)) and theirs[k] != plain(ours[k]):
                            # (in black letter, too, where only one of the two readings is a word, it is that one)
                            self.changed.append((word, "".join(read)))
                            single[0][0], doubt = theirs[k], False
                            break
            if doubt:
                first, last = groups.index(parts[0]), groups.index(parts[-1])
                around = groups[max(0, first - 3):last + 4]
                for p in parts:
                    for w in p:
                        self.unsure[id(w)] = len(self.doubts)
                self.doubts.append((word, "".join("".join(w[0] for w in p) + ("" if p[-1][6] == "-" else " ") for p in around).strip()))

    def _add(self, text: str, x0: float, x1: float, bottom: float, size: float, font: str, doubt: int | None = None, lean: float = 0.0) -> None:
        self.chars.append({"text": text, "x0": x0, "x1": x1, "top": bottom - size, "bottom": bottom, "size": size, "fontname": font, "upright": True, "matrix": (1, 0, 0, 1, 0, 0), "doubt": doubt, "page_x": x0 - lean})

    @staticmethod
    def _slope(lines: list, ink: np.ndarray) -> float:
        lines = [[w for w in x if len(w[0]) > 2] for x in lines]
        found = [(baseline(ink, x[-1]) - baseline(ink, x[0])) / (x[-1][1] - x[0][1]) for x in lines if len(x) > 2 and x[-1][1] - x[0][1] > 400]
        return median(found) if len(found) > 5 else 0.0

    def find_tables(self) -> list:
        return self.grids

    def close(self) -> None:
        pass


def clean(text: str) -> str:
    text = text.replace("\u200d", "")
    text = "BGBl" if text == "BGBI" else text
    if re.fullmatch(r"[Il|]{2,3}", text) and text != "ll":
        return "I" * len(text)  # Teil II
    return "§" if text == "$" else "„" if text == ",," else re.sub(r"(?<=[a-zäöü])ẞ", "ß", text)


def value(number: str | None, open_letters: bool) -> tuple | None:
    """How a number is written, and its place in the row: "b)" is the second. "i)" follows "h)", or it begins a row of its own."""
    m = re.fullmatch(r"(\(?)(\d+|[a-z]|[ivx]+)([.)])", number or "")
    if not m:
        return None
    if m[2].isdigit():
        return m[1], "1", m[3], int(m[2])
    if len(m[2]) == 1 and not (m[2] == "i" and not open_letters):
        return m[1], "a", m[3], ord(m[2]) - 96
    roman = {"i": 1, "ii": 2, "iii": 3, "iv": 4, "v": 5, "vi": 6, "vii": 7, "viii": 8, "ix": 9, "x": 10, "xi": 11, "xii": 12}.get(m[2])
    return (m[1], "i", m[3], roman) if roman else None


def in_series(nodes: list[Node]) -> list[Node]:
    """"(2)" stands beside "(1)". In a scan the lines are not set in evenly, so the numbers decide and not the indent.
    The order of the text stays as it is."""
    for top in nodes:
        rows: list[tuple[Node, Node, Node | None]] = []  # a node, what it was in, and what stood before it there

        def walk(node: Node) -> None:
            before = None
            for c in node.children:
                rows.append((c, node, before))
                walk(c)
                before = c
        walk(top)
        for node in [top, *(r[0] for r in rows)]:
            node.children = []
        path, inside, known = [top], {}, {}
        # In a law that changes another one, "(2)" can well stand in "a)": the new wording is quoted there.
        amends = any(re.search(r"Fassung|angefügt|eingefügt|ersetzt|geändert|aufgehoben|gestrichen", flatten(r[0].runs)) for r in rows)
        for node, parent, before in rows:
            here = value(node.number, any(known.get(id(n), (0, 0, 0, 0))[1:] == ("a", ")", 8) for n in path))
            if not any(parent is n for n in path):
                parent = inside[id(before)]
            while not any(parent is n for n in path):
                parent = inside[id(parent)]
            if here and here[3] > 1:
                earlier = (*here[:3], here[3] - 1)
                over = path[:next(i for i, n in enumerate(path) if n is parent) + 1]  # what it stands in
                beside = next((known[id(n)] for n in reversed(parent.children) if id(n) in known and known[id(n)][:3] == here[:3]), None)
                if beside == earlier:
                    pass
                elif found := next((n for n in reversed(over) if known.get(id(n)) == earlier), None):
                    parent = inside[id(found)]
                elif here[0] == "(" and here[1] == "1" and known.get(id(parent), (0, 0))[1] == "a" \
                        and not amends:
                    parent = top  # "(2)" stands in no "f)"
            while path[-1] is not parent:
                path.pop()
            parent.children.append(node)
            path.append(node)
            inside[id(node)] = parent
            if here:
                known[id(node)] = here
    return nodes


class ScanReader(Reader):
    stem = ""
    few = 0.015  # how many lines may stand otherwise in the order in which Vision read them; see treaties.order()

    def __init__(self, pdf: Path, numbers: list[int], tables: bool = True, old: bool = False, seen: dict[int, list] | None = None):
        if old:  # the page labels of these files are broken
            sizes = [_size(pdf, n) for n in numbers]
        else:
            with pdfplumber.open(pdf) as opened:
                sizes = [(opened.pages[n - 1].width, opened.pages[n - 1].height) for n in numbers]
        read = answers(pdf, numbers)
        self.sheets, self.stem = [], pdf.stem
        for r, n, s in zip(read, numbers, sizes):
            page = r, picture(pdf, n), *s, second(pdf, n)
            if r.get("turn"):
                page = upright(*page)
            self.sheets.append(Page(*page, old=old, seen=(seen or {}).get(n, ())))
        self.old = old
        self.columns, self.zones, self.before, self.foreign = True, {}, {}, Counter()
        self.scanned = self.alone = self.pictures = 0
        self.lists: list[int] = []
        self.notes, self.items, self.dropped = [], [], []
        for n, page in zip(numbers, self.sheets):
            page.number = n
            page.grids = page.grids if tables else []
            self.dropped += [" ".join(w[0] for w in x) for x in page.on_pictures]
            self._page(page, n, HEAD)
        self.incomplete = self._incomplete(numbers)
        self.scanned = 0  # a drawing that fills the page is a picture that is left out, not a page nobody read
        self._without_imprint()
        self._even_out()

    def _incomplete(self, numbers: list[int]) -> str | None:
        """Pages that the PDF of the source lacks: an empty one between others, or a jump in the printed page numbers."""
        full = [n for n, sheet in zip(numbers, self.sheets) if len(sheet.words) > 5]
        large = {n for n, sheet in zip(numbers, self.sheets) if sheet.width > 800 or sheet.height > 1100}  # a map to fold out: its back is empty
        if empty := [n for n, sheet in zip(numbers, self.sheets) if not sheet.words and full and full[0] < n < full[-1] and n - 1 not in large and n not in BLANK.get(self.stem, ())]:
            return f"page {empty[0]} of the PDF is empty in the source"
        steps = []
        for n, sheet in zip(numbers, self.sheets):
            top = " ".join(w[0] for w in sorted((w for w in sheet.words if w[2] < 0.09 * LONG_SIDE), key=lambda w: w[1]))
            if re.search(r"Bundesgesetzblatt|Tag der Ausgabe|ausgegeben zu", top) and (m := re.match(r"(\d{1,4})\b(?!\.)", top) or re.search(r"(?<!\d )(?<!\. )\b(\d{1,4})$", top)):
                steps.append((int(m[1]) - n, n))
        kept = [(s, n) for k, (s, n) in enumerate(steps) if any(s == t for t, _ in steps[max(k - 2, 0):k] + steps[k + 1:k + 3])]  # one misread number is no jump
        jump = next((b for a, b in zip(kept, kept[1:]) if 0 < b[0] - a[0] < 40), None)
        return f"pages are missing before page {jump[1]} of the PDF of the source" if jump else None

    def _extent(self, body: list[Line]) -> tuple[float, float]:
        """Without specks beside the text, which were read as a letter."""
        left, right = super()._extent([x for x in body if len(x.text.strip()) > 3] or body)
        for x in [x for x in body if len(x.text.strip()) <= 2 and (x.x1 < left - 5 or x.x0 > right + 5)]:
            body.remove(x)
            self.dropped.append(x.text)
        left, right = super()._extent(body)
        # A sign at the edge of the sheet can stick to a line: an edge is where several lines begin or end.
        starts, ends = sorted(x.x0 for x in body), sorted((x.x1 for x in body), reverse=True)
        if len(body) > 15:
            left = next((a for a, b in zip(starts, starts[2:]) if b - a < 14), left)
            right = next((a for a, b in zip(ends, ends[2:]) if a - b < 14), right)
        return left, right

    def _gutter(self, body: list[Line], guess: float) -> float:
        """A scan does not lie exactly in the middle: the white strip near the place where it should be."""
        if getattr(self, "old", False) and abs(guess - (min(x.x0 for x in body) + max(x.x1 for x in body)) / 2) > 40:
            return -1000  # the Reich Law Gazette has two columns, never three
        places = [round(guess) + k for k in range(-16, 17)]
        inked = [[(c["x0"], c["x1"]) for c in x.chars if not c["text"].isspace() and guess - 30 < c["x0"] < guess + 30] for x in body]
        crossed = [sum(any(a < g + 0.5 and b > g - 0.5 for a, b in row) for row in inked) for g in places]
        least = min(crossed)
        runs, run = [], []
        for g, n in zip(places, crossed):
            if n <= least + max(1, 0.03 * len(body)):  # a heading across the page may cross it
                run.append(g)
            elif run:
                runs.append(run)
                run = []
        runs += [run] if run else []
        best = max(runs, key=lambda r: (len(r), -abs((r[0] + r[-1]) / 2 - guess)))
        if len(best) < 4:
            return guess
        # A few numbers may stand out into the strip: where nothing at all is printed, it is surely white.
        empty, run = [], []
        for g in best:
            run = run + [g] if crossed[g - places[0]] == least else []
            empty = max(empty, run, key=len)
        best = empty if len(empty) > 3 else best
        return (best[0] + best[-1]) / 2

    def _without_imprint(self) -> None:
        """Who publishes the gazette and what it costs, up to the next notice on the page or to its end."""
        kept, inside, strange, closed, notice = [], None, [], False, None
        for x in self.items:
            text = x.text.strip() if isinstance(x, Line) else ""
            if NOTICE.match(text):
                notice = x.leaf
            if notice == getattr(x, "leaf", 0) and isinstance(x, Line) or RUNNING.match(text) and x.top < 160:
                self.dropped.append(text)
                continue
            if PRINTER.match(text):  # stands on its own next to the imprint, and does not end it
                self.dropped.append(text)
                continue
            if inside == x.leaf and isinstance(x, Line) and (x.centre or x.bold or re.fullmatch(r"(?:Bekanntmachung|Gesetz|Verordnung|Abkommen|Vereinbarung|Hinweis)", text)) and re.match(r"(?:Bekanntmachung|Gesetz|Verordnung|Berichtigung|Hinweis|Abkommen|Vertrag|Vereinbarung|Übereinkommen|Protokoll|Artikel|Anlage|Anhang|§|\w+ (?:Verordnung|Gesetz))", text) and len(text) < 90 and not re.match(r"Bekanntmachungen(?:,$| sowie .*veröffentlicht)", text):  # the imprint has this word at the beginning of a line
                inside = None
            elif IMPRINT.match(text):
                inside, closed = x.leaf, False
            elif closed and not re.search(r"Bundesanzeiger|Postvertriebsst|Postfach|Gebühr bezahlt|\bZ ?\d{4,5}|[\d.,]+ ?%|[Ss]teuersatz|steuer enthalten", text):
                inside = None
            if inside == x.leaf and re.search(r"Im Bezugspreis|steuer enthalten|[Ss]teuersatz beträgt$|\d ?%\.?$", text):  # its last sentence; the end of it can stand above, next to the address
                closed = True
            if inside != x.leaf:
                closed = False
            elif re.match(r"Artikel \d|Geschehen zu|GESCHEHEN zu|Im Auftrag|Bonn, den \d|Vom \d+\. ", text):
                self.notes.append(f"taken for the imprint: “{text[:40]}”")
            if inside == x.leaf or re.fullmatch(r"Z ?\d{4,5} ?[A-Z]|Nr\. ?\d+ ?\W? ?Tag der Ausgabe: ?Bonn, den .{8,22}\d{4} ?\d{0,4}", text):
                self.dropped.append(text)
                words = re.findall(r"[^\W\d_]{4,}", text.lower())
                strange += [text] if inside == x.leaf and len(words) > 1 and len(set(words) - IMPRINT_WORDS) > len(words) / 2 else []
            else:
                kept.append(x)
        self.items = kept
        for leaf in {x.leaf for x in kept if isinstance(x, Line) and x.top > 700 and LEFT.search(x.text)}:  # small print at the foot of the page, whose beginning was misread
            small, last = [], None
            for x in sorted((x for x in kept if isinstance(x, Line) and x.leaf == leaf and x.top > 680), key=lambda x: -x.top):
                if last is None or last - x.top < 8.6:
                    small.append(x)
                    last = x.top
                else:
                    break
            if any(LEFT.search(x.text) for x in small) and len(small) > 2:
                self.dropped += [x.text.strip() for x in small]
                kept = self.items = [x for x in kept if not any(x is y for y in small)]
        if left := next((x.text.strip() for x in kept if isinstance(x, Line) and LEFT.search(x.text)), None):
            self.notes.append(f"a line of the imprint is left: “{left[:60]}”")
        if len(strange) > 1 and self.stem not in SEEN:
            self.notes.append(f"{len(strange)} lines were taken for the imprint: “{strange[0][:60]}”")

    def nodes(self) -> list[Node]:
        """The title that stands above a notice is a heading even where its letters are thin."""
        first = [x for x in self.items[:14] if isinstance(x, Line)]
        end = next((k for k, x in enumerate(first) if re.match(r"Vom \d", x.text.strip())), None)
        if end is not None and all(x.leaf == first[0].leaf and (x.centre or x.bold) for x in first[:end + 1]):
            for x in first[:end + 1]:
                x.bold = x.centre = True
        title = False  # whether the line before is one of a title
        for x in self.items:
            if not isinstance(x, Line):
                title = False
                continue
            if re.fullmatch(r"\W?\s?(?:Artikel|Art\.) \d+[a-z]?", x.text.strip()) and x.x0 > (x.right or 540) - 60 - (170 if x.right else 420):
                x.bold = x.centre = True  # on a line of its own, set in: a heading, also where it is a little off the middle
            full = x.x1 - x.x0 > 0.6 * ((x.right or 540) - 60)
            item = full and MARK.match(x.text.strip())
            if item or not x.centre and not (title and x.bold) and (full or x.text.rstrip().endswith("-")):
                x.bold = False  # old print is uneven: a full line of text is not bold, and no single word in it
                x.centre = x.centre and not item
                for r in x.runs:
                    r.kind = "text" if r.kind == "b" else r.kind
            title = x.bold and x.centre
        self.tree = in_series(super().nodes())
        return self.tree

    def raw(self) -> str:
        """All words in the order in which Vision read them."""
        return "\n".join("".join(w[0] + ("-\n" if w[6] == "-" else w[6]) for w in sheet.words) for sheet in self.sheets)

    def _even_out(self) -> None:
        """No two pages lie on the scanner alike. Full lines end at the same place on all of them, and in all columns."""
        blocks: dict[tuple, list[Line]] = {}  # the lines of a page, or of one column on it
        for x in self.items:
            if isinstance(x, Line):
                blocks.setdefault((x.leaf, x.page if x.right else 0), []).append(x)
        ends = {}
        for key, lines in blocks.items():
            at = Counter(round(x.x1) for x in lines)
            best = max(at, key=lambda k: at[k - 1] + at[k] + at[k + 1])
            if at[best - 1] + at[best] + at[best + 1] >= 4:
                ends[key] = best
        for key, lines in blocks.items():
            for a, b in zip(lines, lines[1:]):  # indented as a whole, not centred
                if key in ends and min(a.x1, b.x1) > ends[key] - 4 and abs(a.x0 - b.x0) < 3:
                    a.centre = b.centre = False
        for wide in (True, False):
            keys = [k for k in ends if (k[1] == 0) == wide]
            right = median(ends[k] for k in keys) if keys else 0
            for key in keys:
                move = right - ends[key]
                for x in blocks[key]:
                    x.x0, x.x1, x.right = x.x0 + move, x.x1 + move, right
                    x.chars = [{**c, "x0": c["x0"] + move, "x1": c["x1"] + move} for c in x.chars]

    def same_signs(self) -> None:
        """"1)" or "I)" between "k)" and "m)" is the letter l: the three look alike."""
        marks = [(x, m[0]) for x in self.items if isinstance(x, Line) and (m := re.match(r"\w{1,2}\)", x.text))]
        for (a, before), (x, here), (b, after) in zip(marks, marks[1:], marks[2:]):
            if before == "k)" and here in ("1)", "I)") and after == "m)":
                x.chars = [{**c, "text": "l"} if c is x.chars[0] else c for c in x.chars]
                x.runs[0].text = re.sub(r"^\s*[1I]", "l", x.runs[0].text)

    def tariff(self, pdf: Path) -> list[str]:
        """The three columns of the customs nomenclature as a table. How many dashes stand before a name is counted in the picture,
        and it must fit how far the name is set in; what is said about each row where the two differ is returned."""
        out, unsure, node, last = [], [], None, None
        left = leaf = 0
        for x in self.items:
            text = x.text.strip() if isinstance(x, Line) else ""
            if re.match(r"Position\s+Unterposition\s+Warenbezeichnung$", text):
                if node is None:
                    node = Node("table", rows=[[[Run(w)] for w in text.split()]], header_rows=1)
                    out.append(node)
                else:
                    self.dropped.append(text)  # the head of the table again, on the next page
                last, left, leaf = None, x.x0, x.leaf
                ink = picture(pdf, leaf)
                sheet = next(p for p in self.sheets if p.number == leaf)
                continue
            if node is None or not isinstance(x, Line) or x.leaf != leaf or x.bold and x.centre or x.x0 < left - 1 \
                    or x.centre and x.x0 > left + 150 and not re.match(r"[–—-]", text):
                node = None if not (isinstance(x, Line) and x.bold and x.x0 > left + 90 and not x.centre) else node
                out.append(x)
                continue
            cells = [[c for c in x.chars if a <= (c["x0"] + c["x1"]) / 2 - left < b] for a, b in ((-9, 38), (38, 100), (100, 999))]
            codes = ["".join(c["text"] for c in part).strip() for part in cells[:2]]
            if not any(codes) and last is not None and x.top - last.top < 1.5 * x.size:
                node.rows[-1][2] = _join(node.rows[-1][2], _runs(cells[2], x.size))
                last = x
                continue
            name = cells[2]
            while name and re.match(r"[\s–—·•-]", name[0]["text"]):
                self.dropped.append(name[0]["text"])
                name = name[1:]
            scale = ink.shape[1] / sheet.width
            first = x.chars[0]
            shift = first["x0"] - first["page_x"]
            a, b = int((left + 108 - shift) * scale), int((name[0]["page_x"] - 0.8) * scale) if name else 0
            y0, y1 = int((x.top + 0.35 * x.size) * scale), int((x.top + 0.85 * x.size) * scale)
            columns = (ink[y0:y1, a:b].any(axis=0) if b > a else np.zeros(0, bool)).astype(int)
            edges = np.flatnonzero(np.diff(np.concatenate([[0], columns, [0]])))
            count = sum(1 for k in range(0, len(edges), 2) if edges[k + 1] - edges[k] > 0.3 * x.size * scale)
            deep = round((name[0]["x0"] - left - 109.5) / 8.7) if name else 0
            words = "".join(c["text"] for c in name)
            if count != deep:
                unsure.append((leaf, codes[1] or codes[0] or "–", f"{count} Striche vor „{words[:40].strip()}“"))
            node.rows.append([[Run(codes[0])] if codes[0] else [], [Run(codes[1])] if codes[1] else [], [Run("– " * count), *_runs(name, x.size)] if count else _runs(name, x.size)])
            last = x
        for n in out:
            if isinstance(n, Node) and not hasattr(n, "leaf"):
                n.leaf = 0
        self.items = out
        return unsure

    def doubts(self, numbers: list[int]) -> list[tuple[int, str, str]]:
        """(page, the word, the words around it) for the doubts in what is still among the items."""
        kept = {(item.leaf, c["doubt"]) for item in self.items if isinstance(item, Line) for c in item.chars if c.get("doubt") is not None}
        return [(n, *sheet.doubts[k]) for n, sheet in zip(numbers, self.sheets) for k in range(len(sheet.doubts)) if (n, k) in kept]
