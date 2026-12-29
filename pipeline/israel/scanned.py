"""Words that Google Vision found on scanned pages (`common/vision.py`) -> paragraphs of the Hebrew text.

Vision reads the letters well, but often runs on from one column into the next. So the order is worked out here from
where each word stands: columns, lines, paragraphs. The text in other languages beside the Hebrew is left out, and so
are the running heads and page numbers. `doubts` says what speaks against showing the result; nothing is corrected.
"""
from __future__ import annotations

import gzip
import json
import re
from collections import Counter
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from functools import lru_cache
from pathlib import Path
from statistics import median

import numpy as np

from common.law_model import Run
from israel.pdf_text import Unsupported

ROOT = Path(__file__).resolve().parents[2]
KEPT = ROOT / "data" / "ocr" / "israel"  # what Vision read; on the branch "ocr"
MARK = "recognised: true"  # in the front matter of the pages made here
_HEB, _LAT = re.compile("[א-ת]"), re.compile("[A-Za-z\u00c0-\u024f\u0400-\u04ff]")
_POINTS = re.compile("[\u0591-\u05bd\u05bf-\u05c7\u200e\u200f\u202a-\u202e]")
_START = re.compile(r"(?:סעיף \d{1,3}[א-ת]?[.:](?= \S)|\((?:\d{1,3}|[א-ת]{1,2}\d?|[ivx]{1,4}|[a-z])\)|(?:\d{1,3}(?:\.\d{1,2})*|[א-ת]{1,2}|[IVXivx]{1,4})[.)]|\d{1,2}(?:\.\d{1,2})+|[•·●–—-])(?=\s|$)")
_HYPHEN = re.compile("[-־–¬]$")


def hebrew(text: str) -> int:
    return len(_HEB.findall(text))


def latin(text: str) -> int:
    return len(_LAT.findall(text))


@dataclass
class Word:
    text: str
    x0: float
    y0: float
    x1: float
    y1: float
    sure: int
    after: str
    i: int  # its place in Vision's own order

    @property
    def weak(self) -> bool:
        """A stain, or the edge of a word in the next column: unless it stands inside a Hebrew line."""
        return self.sure < 60 and not hebrew(self.text) and latin(self.text) > 0

    @property
    def cy(self) -> float:
        return (self.y0 + self.y1) / 2


@dataclass
class Row:
    words: list[Word]  # as they are read
    page: int
    left: float = 0  # the column it stands in
    right: float = 0
    size: float = 0  # median height of its words
    note: bool = False
    region: int = 0
    parts: list[tuple[str, str]] = field(default_factory=list)  # (kind, text)

    @property
    def x0(self) -> float:
        return min(w.x0 for w in self.words)

    @property
    def x1(self) -> float:
        return max(w.x1 for w in self.words)

    @property
    def y(self) -> float:
        return median(w.cy for w in self.words)

    @property
    def text(self) -> str:
        return "".join(t if k == "text" else f" {t} " for k, t in self.parts).strip()


# The word "סימן" before its number in a heading, spaced out or glued: "סי מן כה", "סימזח", "סי מז כו".
_SIGN = re.compile(r"^סי ?מ(?:י?ן|ז) ?(?=(?:[כלמ]?[א-ט]|[יכלמ]|י[א-ט]|ט[וז])(?:[^א-ת]|$))")
# Gershayim that were read as two letters, in words that are nothing else: "התשלייו", "עפייי", "בסייק".
_QUOTES = re.compile(r"(?<=\bתש[סנמלכעפצ])יי(?=[א-ת]\b)|(?<=\bהתש[סנמלכעפצ])יי(?=[א-ת]\b)|(?<=\bעפ)יי(?=י\b)|(?<=\bע)יי(?=י\b)|(?<=\bהנ)יי(?=ל\b)"
                     r"|(?<=\bס)יי(?=ק\b)|(?<=\b[בלמהכ]ס)יי(?=ק\b)|(?<=\bבע)יי(?=מ\b)")


# ─── A page: straightened words, then columns, then lines ───────────────────

def words_of(page: dict) -> list[Word]:
    out = []
    width, height, turn = page["w"], page["h"], page.get("turn", 0)
    for i, (text, x0, y0, x1, y1, sure, after, _) in enumerate(page["words"]):
        if turn == 180:
            x0, y0, x1, y1 = width - x1, height - y1, width - x0, height - y0
        elif turn == 90:
            x0, y0, x1, y1 = y0, width - x1, y1, width - x0
        elif turn == 270:
            x0, y0, x1, y1 = height - y1, x0, height - y0, x1
        text = _POINTS.sub("", text)
        # A sign that touches a word belongs to it; one that stands alone is often a stain.
        touches = after == "" or i > 0 and page["words"][i - 1][6] == ""
        if not text or not re.search(r"\w", text) and (text in "|!`~^_¡׀" or sure < 60 and not (touches and text in ".,;:'\"/()-־%°")):
            if out and after:  # the space or the end of the line after it is still there
                out[-1].after = "\n" if "\n" in (after, out[-1].after) else out[-1].after or after
            continue
        out.append(Word(_QUOTES.sub('"', text), x0, y0, x1, y1, sure, after, i))
    slopes = [(b.cy - a.cy) / ((b.x0 + b.x1) / 2 - (a.x0 + a.x1) / 2) for a, b in _far(out)]
    if len(slopes) > 5:
        slope = median(slopes)
        for w in out:
            shift, move = slope * (w.x0 + w.x1) / 2, slope * w.cy
            w.y0, w.y1, w.x0, w.x1 = w.y0 - shift, w.y1 - shift, w.x0 + move, w.x1 + move
    return out


def _far(words: list[Word]):
    """The first and the last word of each long line, as Vision has the lines."""
    line: list[Word] = []
    for w in words:
        if line and w.i != line[-1].i + 1:
            line = []
        line.append(w)
        if w.after in "\n-" and w.after:
            if len(line) > 3 and abs(line[0].x0 - line[-1].x0) > 300:
                yield line[0], line[-1]
            line = []


def _core(w: Word) -> tuple[float, float]:
    """Where the word surely stands: its frame often reaches a little into the gutter."""
    trim = min((w.y1 - w.y0) * 0.35, (w.x1 - w.x0) * 0.3)
    return w.x0 + trim, w.x1 - trim


def _margins(words: list[Word], width: float):
    """What may be the strip of the facing page that the scan caught at either edge: (the strip, the rest)."""
    if len(words) < 20:
        return
    cores = sorted(_core(w) for w in words)
    gaps, end = [], cores[0][1]
    for x0, x1 in cores:
        if x0 - end > width * 0.012:
            gaps.append((end, x0))
        end = max(end, x1)
    for a, b in gaps:
        left, right = [w for w in words if _core(w)[1] <= a + 1], [w for w in words if _core(w)[0] >= b - 1]
        for strip, rest in ((left, right), (right, left)):
            span = max(w.x1 for w in strip) - min(w.x0 for w in strip)
            edge = min(w.x0 for w in strip) < width * 0.12 if strip is left else max(w.x1 for w in strip) > width * 0.88
            text = "".join(w.text for w in strip)
            narrow = span < width * 0.075 or span < width * 0.15 and b - a > width * 0.035
            bound = span < width * 0.28 and b - a > width * 0.06  # a wide strip, beyond the binding
            if edge and (narrow or bound) and hebrew(text) + latin(text) > len(strip) * 1.2 \
                    and len(strip) < len(rest) * (0.5 if bound else 0.3) and len(_lines(strip)) > 3:
                yield strip, rest


def _strays(words: list[Word], width: float) -> tuple[list[Word], list[Word]]:
    """A few words far out at the edge: a page number or a scrap of the facing page."""
    cores = sorted(_core(w) for w in words)
    end = cores[0][1]
    for x0, x1 in cores:
        if x0 - end > width * 0.08:
            left, right = [w for w in words if _core(w)[1] <= end + 1], [w for w in words if _core(w)[0] >= x0 - 1]
            for few, rest in ((left, right), (right, left)):
                outer = min(w.x0 for w in few) < width * 0.12 if few is left else max(w.x1 for w in few) > width * 0.85
                if outer and len(few) <= 8 < len(rest) / 5:
                    return rest, few
        end = max(end, x1)
    return words, []


def _gutter(words: list[Word], size: float, known: list[float], width: float):
    """The longest stretch of the region that a blank strip divides: (rows, x, top, bottom)."""
    core = np.array([_core(w) for w in words])
    ys = np.array([(w.y0, w.y1, w.cy) for w in words])
    order = np.argsort(ys[:, 2])
    core, ys = core[order], ys[order]
    middle, best = core.mean(axis=1), None
    half = size * 0.35
    broad = core[:, 1].max() - core[:, 0].min() > width * 0.45
    if not broad and core[:, 1].max() - core[:, 0].min() < width * 0.3:
        return None
    for x in np.arange(core[:, 0].min() + size * 3, core[:, 1].max() - size * 3, 8.0):
        crossing = (core[:, 1] > x - half) & (core[:, 0] < x + half)
        if crossing.mean() > 0.6:
            continue
        cuts = [(-1e9, -1e9), *((a, b) for a, b in ys[crossing][:, :2]), (1e9, 1e9)]
        near = broad and any(abs(x - k) < 14 for k in known)
        top = -1e9
        for a, b in cuts[1:]:
            if a - top < size * 4:  # room for less than four lines
                top = max(top, b)
                continue
            inside = (ys[:, 2] > top) & (ys[:, 2] < a) & ~crossing
            top = max(top, b)
            if inside.sum() < 4:
                continue
            right, left = inside & (middle > x), inside & (middle < x)
            if right.sum() < 2 or left.sum() < 2:
                continue
            rows = min(np.unique(np.round(ys[side, 2] / size / 1.3)).size for side in (right, left))
            wide = min(core[side, 1].max() - core[side, 0].min() for side in (right, left))
            if wide < size * 5:
                continue
            if not broad and rows < 14:
                continue
            if rows < 8 and not near:  # a short one has to be plain to see
                strip = core[right, 0].min() - core[left, 1].max()
                if rows < 4 or strip < size * 2.5 or not broad:
                    continue
            score = rows + (4 if near else 0)
            if best is None or score > best[0]:
                best = (score, x, ys[inside, 2].min(), ys[inside, 2].max(), rows)
    return best


def columns(words: list[Word], width: float, known: list[float]) -> list[list[Word]]:
    """Regions in reading order: from right to left where a gutter runs down, and from top to bottom."""
    if len(words) < 6:
        return [words] if words else []
    size = median(w.y1 - w.y0 for w in words)
    best = _gutter(words, size, known, width)
    if best is None:
        return [words]
    _, x, top, bottom, rows = best
    if rows >= 8:
        known.append(float(x))
    above, below = [w for w in words if w.cy < top - 1], [w for w in words if w.cy > bottom + 1]
    inside = [w for w in words if top - 1 <= w.cy <= bottom + 1]
    right, left = [w for w in inside if sum(_core(w)) / 2 > x], [w for w in inside if sum(_core(w)) / 2 <= x]
    return [r for part in (above, right, left, below) for r in columns(part, width, known)]


def _lines(words: list[Word]) -> list[list[Word]]:
    out: list[list[Word]] = []
    for w in sorted(words, key=lambda w: w.cy):
        if out and w.cy - median(v.cy for v in out[-1]) < max(8, 0.5 * median(v.y1 - v.y0 for v in out[-1])):
            out[-1].append(w)
        else:
            out.append([w])
    return out


# The number of an article on a line of its own, also where the word was misread ("סערף 5", "יל סעיף 5", "יף 15").
_NAMED = re.compile(r"\W*(?:סעיף|סימן|פרק|חלק|שער|נספח|תוספת|לוח|פרוטוקול|הסכם|אמנה|אמנת|חוקת|הצהרה|הצהרת|מכתב|חילופי?|תקנה|מבוא|הקדמה|\(\d\))")
_HEAD = re.compile(r"(?:[^\sא-ת]{1,6} |[א-ת.]{1,2} )?(?:ס?ע[א-ת]{0,2}[ףפרתן]|ס ?ע ?[א-ת]{0,2}|יף|סעיסעיף|סעייף)\W{0,2} ?(\d{1,3}(?: ?[א-ה](?![א-ת]))?)[^\w(]{0,2}")
_SPACED = re.compile(r"(?<![א-ת])(?:[א-ת] ){2,}[א-ת](?![א-ת])")


def _tidy(row: Row) -> None:
    """Spaced-out words, the word סעיף whose first letter was lost, and full stops that jumped before their number."""
    if row.parts and row.parts[0][0] == "text":
        text = _SPACED.sub(lambda m: m[0].replace(" ", ""), row.parts[0][1])
        text = re.sub(r"^\W{0,2}(?:[סטמםo0]\W{0,2})?ע ?י ?[ףת]\.?(?= ?\d)", "סעיף", text)
        text = re.sub(r"^(ס ?ע ?י ?ף|ס ?י ?מ ?ן|פ ?ר ?ק|ח ?ל ?ק)(?= ?(?:\d|[IVX]|[א-ת]['׳.]?$|$))", lambda m: m[0].replace(" ", "") + " ", text)
        text = re.sub(r"^(סעיף|סימן|פרק|חלק) +", r"\1 ", text)
        text = re.sub(r"^(סעיף \d{1,3}) ?[I|!'’:.,*-]$", r"\1", text)
        text = re.sub(r"^\.(\d{1,3})(?= )", r"\1.", text)
        row.parts[0] = ("text", text)
    if row.parts and row.parts[-1][0] == "text":
        row.parts[-1] = ("text", re.sub(r"(?<= )\.(\d+)$", r"\1.", row.parts[-1][1]))


_DASH = re.compile("[-–—־]+")


def rows_of(region: list[Word], page: int) -> list[Row]:
    rows = []
    for line in _lines(region):
        by = sorted(line, key=lambda w: w.x0)
        while by and by[0].weak:
            by.pop(0)
        while by and by[-1].weak:
            by.pop()
        if not by:
            continue
        line = by
        # Vision often puts a dash at the end of the line it stands in.
        dashes = [w for w in line if _DASH.fullmatch(w.text)] if sum(hebrew(w.text) > 1 for w in line) > 2 else []
        line = [w for w in line if w not in dashes]
        # Vision has the right order inside a stretch that it read in one go, also for numbers and Latin words.
        line.sort(key=lambda w: w.i)
        chunks: list[list[Word]] = []
        for w in line:
            back = chunks and hebrew(w.text) and hebrew(chunks[-1][-1].text) and w.x1 > chunks[-1][-1].x0 + (w.y1 - w.y0)  # to the right again
            if chunks and w.i - chunks[-1][-1].i <= 2 and chunks[-1][-1].after not in ("\n", "-") and not back:
                chunks[-1].append(w)
            else:
                chunks.append([w])
        chunks.sort(key=lambda c: -max(w.x1 for w in c))
        for d in dashes:
            middle = (d.x0 + d.x1) / 2
            spot = min(((c, n) for c, chunk in enumerate(chunks) for n, w in enumerate(chunk) if (w.x0 + w.x1) / 2 > middle),
                       key=lambda at: (chunks[at[0]][at[1]].x0 + chunks[at[0]][at[1]].x1) / 2, default=None)
            if spot is None:
                chunks[0].insert(0, d)
            else:
                chunks[spot[0]].insert(spot[1] + 1, d)
                before = chunks[spot[0]][spot[1]]
                tight = before.x0 - d.x1 < (before.y1 - before.y0) * 0.12
                before.after = "" if tight and before.after not in ("\n", "-") else before.after or " "
            d.after = d.after if spot and before.after == "" and d.after == "" else " "
        row = Row([w for c in chunks for w in c], page)
        letters = [w.y1 - w.y0 for w in row.words if re.search(r"\w", w.text)]
        row.size = median(letters or [w.y1 - w.y0 for w in row.words])
        base = median([w.y1 for w in row.words if re.search(r"\w", w.text)] or [w.y1 for w in row.words])
        for c, chunk in enumerate(chunks):
            for n, w in enumerate(chunk):
                last = n == len(chunk) - 1
                space = " " if not last and w.after or last and c < len(chunks) - 1 else ""
                raised = re.fullmatch(r"\d{1,2}|\*", w.text) and len(row.words) > 2 and row.size > 0 \
                    and w.y1 - w.y0 < row.size * 0.72 and w.y1 < base - row.size * 0.25
                if raised:
                    row.parts.append(("sup", w.text))
                    if space:
                        row.parts.append(("text", " "))
                elif row.parts and row.parts[-1][0] == "text":
                    row.parts[-1] = ("text", row.parts[-1][1] + w.text + space)
                else:
                    row.parts.append(("text", w.text + space))
        _tidy(row)
        digits = [w for w in row.words if re.fullmatch(r"\d", w.text)]  # "ס ע י ף  3 2": the figures run from left to right
        if len(digits) in (2, 3) and re.fullmatch(r"סעיף[ \d.]*", re.sub(r"(?<=[א-ת]) (?=[א-ת])", "", row.text)) and len(digits) == len(re.findall(r"\d", row.text)):
            row.parts = [("text", "סעיף " + "".join(w.text for w in sorted(digits, key=lambda w: w.x0)))]
        rows.append(row)
    if rows:
        x0s, x1s = sorted(r.x0 for r in rows), sorted(r.x1 for r in rows)
        left, right = x0s[len(x0s) // 8], x1s[-1 - len(x1s) // 8]
        for r in rows:
            r.left, r.right = left, right
    return rows


# ─── The whole file ─────────────────────────────────────────────────────────

_FOOT = re.compile(r"כתבי ?[- ]?אמנה|^\W*\d{1,4}\W*$|^\W*(?:עמוד|עמ')\W*\d+")


_PRINTER = re.compile(r"המחיר ?:? ?\d|המדפיס הממשלתי|^\W*ה?תוכן\W*$|^\W*עמוד\W*\d*\W*$|ISSN")


def _key(text: str) -> str:
    return re.sub("[^א-ת]", "", text)[:24]


class Scan:
    def __init__(self, pages: list[dict], vocabulary: frozenset[str]):
        self.dropped: list[str] = []
        self.rows: list[list[Row]] = []  # Hebrew lines, page by page
        self.count = Counter()
        known: list[float] = []
        texts = [" ".join(w[0] for w in page["words"]) for page in pages]
        self.lost: list[str] = []
        self.numbers: list[str] = []  # lines of numbers that were left out: the columns of a table
        for n, page in enumerate(pages, 1):
            words = words_of(page)
            if sum(hebrew(w.text) > 1 for w in words) < 8:
                self.rows.append([])
                continue
            width = page["h"] if page.get("turn") in (90, 270) else page["w"]
            beside = f"{texts[n - 2] if n > 1 else ''} {texts[n] if n < len(texts) else ''}"
            for _ in range(2):  # at the left and at the right
                for strip, rest in _margins(words, width):
                    if self._facing([w.text for w in strip if hebrew(w.text) > 3], beside, vocabulary):
                        words = rest
                        break
                else:
                    break
            words, few = _strays(words, width)
            self.dropped += [w.text for w in few]
            near = list(known[-3:])
            found = list(near)
            regions = columns(words, width, found)
            rows = []
            for i, region in enumerate(regions):
                for row in rows_of(region, n):
                    row.region = i
                    rows.append(row)
            known += found[len(near):]
            rows = self._hebrew(rows)
            self.rows.append(rows)
        self._heads(len(pages))
        self._masthead()

    def _facing(self, strip: list[str], beside: str, vocabulary: frozenset[str]) -> bool:
        """The words of the facing page are on that page, or are cut in the middle. Otherwise the strip is a column."""
        if len(strip) < 6 or sum(t in beside for t in strip) > len(strip) * 0.4:
            return True
        sound = sum(known_word(t, vocabulary) for t in strip) / len(strip)
        if 0.7 < sound < 0.9:
            self.lost += strip
        return sound < 0.8

    def _masthead(self) -> None:
        """Takes out the name of the gazette above the title."""
        for rows in self.rows:
            if rows:
                for r in [r for r in rows if _PRINTER.search(r.text)]:
                    rows.remove(r)
                    self.dropped.append(r.text)
                for r in rows[:8]:
                    if any(SequenceMatcher(None, _key(r.text), name).ratio() > 0.7 for name in ("רשומות", "כתביאמנה", "מדינתישראל", "ישראל")):
                        rows.remove(r)
                        self.dropped.append(r.text)
                    elif hebrew(r.text) > 25:
                        break
                break

    def _hebrew(self, rows: list[Row]) -> list[Row]:
        """Without the lines in other languages, and the numbers that belong to them."""
        out: list[Row] = []
        kinds = ["h" if (h := hebrew(r.text)) and h >= latin(r.text) else "l" if latin(r.text) else "n" for r in rows]
        foreign = {i for i in {r.region for r in rows}
                   if sum(latin(r.text) for r in rows if r.region == i) > sum(hebrew(r.text) for r in rows if r.region == i)}
        for i, r in enumerate(rows):
            kind = kinds[i]
            if kind == "n":
                around = [k for k in (kinds[i - 1] if i else "", kinds[i + 1] if i + 1 < len(rows) else "") if k in "hl" and k]
                kind = "h" if around and all(k == "h" for k in around) else "l"
            if kind == "h":
                out.append(r)
            elif kinds[i] == "n" and r.region not in foreign and re.search(r"\d", r.text) and not _FOOT.search(r.text):
                self.numbers.append(r.text)
        body = median(r.size for r in out) if out else 0
        for i in range(len(out) - 1, -1, -1):  # small lines at the foot of a column
            below = out[i + 1] if i + 1 < len(out) else None
            if out[i].size < body * 0.86 and hebrew(out[i].text) > 8 and (below is None or below.note or below.y < out[i].y or _FOOT.search(below.text)) \
                    and out[i].y > max(r.y for r in rows) * 0.55:
                out[i].note = True
        for i, r in enumerate(out):  # the first of them has a mark; otherwise it is the last line of the text
            if r.note and not (i and out[i - 1].note) and not (r.parts[0][0] == "sup" or re.match(r"\W{0,2}(?:\d{1,2}\b|\*)", r.text)):
                r.note = False
        return out

    def _heads(self, pages: int) -> None:
        """Takes out page numbers and the lines that come again at the edges of the pages."""
        edge = Counter()
        for rows in self.rows:
            if rows:
                edge.update({_key(r.text) for r in self._edges(rows) if len(_key(r.text)) > 3})
        for p, rows in enumerate(self.rows):
            if not rows:
                continue
            bottom = max(r.y for r in rows)
            edges = {id(r) for r in self._edges(rows)}
            foot = min([r.y for r in rows if id(r) in edges and "כתבי" in r.text and "אמנה" in r.text and r.y > bottom - 200] or [1e9])
            keep = []
            for r in rows:
                again = edge[_key(r.text)] >= max(3, pages * 0.2) and not re.match("(?:סעיף|פרק|סימן|חלק|נספח)", r.text)
                alone = not re.search("[א-ת]{2}", r.text) and not re.search(r"\d.*\d.*\d.*\d.*\d", r.text) and len(r.text) < 8
                if id(r) in edges and (again or alone or _FOOT.search(r.text) and len(r.text) < 160) or r.y >= foot - 4:
                    self.dropped.append(r.text)
                else:
                    keep.append(r)
            self.rows[p] = keep

    @staticmethod
    def _edges(rows: list[Row]) -> list[Row]:
        ys = sorted(r.y for r in rows)
        return [r for r in rows if r.y <= ys[min(2, len(ys) - 1)] + 5 or r.y >= ys[max(-3, -len(ys))] - 5]

    # ─── Lines -> paragraphs ────────────────────────────────────────────────

    def paragraphs(self, make, words: frozenset[str]) -> list:
        rows = [r for page in self.rows for r in page]
        if not rows:
            raise Unsupported("no Hebrew text")
        body = median(r.size for r in rows)
        out: list = []
        last: Row | None = None
        was = marked = titled = False
        gaps = [b.y - a.y for a, b in zip(rows, rows[1:]) if a.page == b.page and 0 < b.y - a.y < body * 4]
        lead = median(gaps) if gaps else body * 1.5
        for r in [r for r in rows if not r.note] + [r for r in rows if r.note]:
            text = r.text
            if head := None if r.note else self._article(r, last):
                out.append(make(runs=[Run(head)], centred=True, bold=True, note=False))
                last, was, marked, titled = r, True, False, True
                continue
            wide = r.right - r.left
            before, after = r.x0 - r.left, r.right - r.x1
            centred = wide > 0 and min(before, after) > wide * 0.07 and abs(before - after) < wide * 0.12
            mark = _START.match(text)
            joined = last is not None and last.page == r.page and 0 < r.y - last.y
            far = joined and r.y - last.y > lead * 1.45
            if centred and not was and joined and not far and not titled and last.x0 - last.left < wide * 0.1 and not re.search(r"[.;:]\W*$", last.text) \
                    and not _NAMED.match(text):
                centred = False  # the end of a sentence
            if titled and not mark and not centred and 1 < hebrew(text) and wide > 0 and r.x0 - r.left > wide * 0.2 and not re.search(r"[.;:,]$", text):
                centred = True  # the name of the article, at the right edge
            new = last is None or titled or bool(mark) or centred != was or far or centred and re.match(r"ס ?ע ?י ?ף\b|פרק\b|חלק\b", text) is not None
            if not new:
                short = last.x0 - last.left > wide * 0.12
                indented = r.right - r.x1 > r.size * 0.9 and last.right - last.x1 < r.size * 0.9
                ended = re.search(r"[.;:]\W*$", last.text) is not None
                new = not centred and (short and (ended or indented) or indented and not marked and (ended or short))
                if centred and joined and abs(r.size - last.size) > body * 0.25:
                    new = True
            if r.note:
                new = last is None or not last.note or r.parts[0][0] == "sup" or bool(re.match(r"[\d*]", text)) or last.page != r.page
            if new:
                out.append(make(runs=[], centred=centred and not r.note, bold=centred and not r.note, note=r.note))
                marked = bool(mark)
            self._add(out[-1].runs, r, words)
            last, was, titled = r, centred, False
        signing = False
        for p in out:
            text = "".join(run.text for run in p.runs).strip()
            if p.bold and len(text) < 120:
                fixed = _SIGN.sub("סימן ", text)
                fixed = re.sub(r"^((?:חלק|פרק) )(!{1,3})(?=\W|$)", lambda m: m[1] + "I" * len(m[2]), fixed)
                if fixed != text:
                    keep = p.runs[0]
                    keep.text, text = fixed, fixed
                    p.runs[1:] = []
            if _NAMED.match(text):
                signing = False
            elif re.match(r"\W*(?:ו?לראיה|בשם (?:ממשלת|מדינת|ה)|(?:נעשה|נחתם|נערך) ב)", text):
                signing = signing or len(out) > 0 and p is not out[0] and not text.startswith("נחתם")
            if signing or re.match(r"[^\w(\"']|[a-z]", text) or re.search(r"(?:[:;,–—-]|; ?(?:או|וכן)|\(--?\))$", text):
                p.bold = p.centred = False  # who signed, or a piece of a sentence
            for run in p.runs:
                run.text = re.sub(r" +([,.;:)])(?=\s|$)", r"\1", re.sub(r"\( +", "(", re.sub(r"\s+", " ", run.text)))
                run.text = re.sub(r"(?<![\d%\]] )(?<![\d%\]½¼¾])%", "[?]%", run.text)  # the number was not read
        return [p for p in out if p.runs and re.search(r"\w", "".join(x.text for x in p.runs))]

    @staticmethod
    def _article(r: Row, last: Row | None) -> str:
        """"סעיף 12", when the line has nothing else and is not the end of a sentence ("כאמור לפי / סעיף 12.")."""
        text = re.sub(r"\s+", " ", r.text)
        m = _HEAD.fullmatch(text)
        if not m or len(r.parts) > 1:
            return ""
        middle = r.right - r.x1 > (r.right - r.left) * 0.15
        open_ = last is not None and last.page == r.page and 0 < r.y - last.y and not re.search(r"[.;:]\W*$", last.text) and last.x0 - last.left < (last.right - last.left) * 0.12
        return "" if open_ and not middle else f"סעיף {m[1].replace(' ', '')}"

    @staticmethod
    def _add(runs: list[Run], row: Row, words: frozenset[str]) -> None:
        parts = [Run(t, kind=k) for k, t in row.parts]
        if runs and runs[-1].kind == "text" and parts[0].kind == "text":
            before, after = runs[-1].text.rstrip(), parts[0].text.lstrip()
            cut, head = re.search("([א-ת]+)([-־–¬\"']?)$", before), re.match("[א-ת]+", after)
            joined = ""
            if cut and head:
                whole = cut[1] + head[0]
                if cut[2] in ("\"", "'") and cut[2]:
                    joined = before[:-1] + after if known_word(whole, words) and not known_word(cut[1], words) else ""
                elif cut[2]:
                    joined = (before[:-1] if known_word(whole, words) or not (cut[1] in words and head[0] in words) else before) + after
                elif cut[1][-1] in "ירו" and len(cut[1]) > 2 and whole not in words and known_word(cut[1][:-1] + head[0], words) \
                        and not (known_word(cut[1], words) and known_word(head[0], words) and f"{cut[1]} {head[0]}" in words):
                    joined = before[:-1] + after  # the hyphen was read as a letter
                elif known_word(whole, words) and not (known_word(cut[1], words) and known_word(head[0], words)):
                    joined = before + after  # the hyphen was not seen
            runs[-1].text = joined or f"{before} {after}"
            parts = parts[1:]
        elif runs:
            runs.append(Run(" "))
        runs += parts

    # ─── What speaks against it ─────────────────────────────────────────────

    def doubts(self, vocabulary: frozenset[str]) -> dict:
        """`flow` is the worst page: how many of its pairs of neighbouring words are found in other laws and treaties.
        Where two columns were read as one it falls."""
        words = [w for page in self.rows for r in page for w in r.words if hebrew(w.text) > 1]
        unknown = [w.text for w in words if not known_word(w.text, vocabulary)]
        table, flow = 0, []
        whole = halves = mixed = lines = foreign = 0
        for page in self.rows:
            for a, b in zip(page, [*page[1:], None]):
                lines += 1
                mixed += any(w.after == "-" or _HYPHEN.search(w.text) and len(w.text) > 2 and w.after == "\n" for w in a.words[:-1])
                cut = re.search("([א-ת]+)[-־–¬]$", a.text)
                head = re.match("[א-ת]+", b.text) if b and cut and not a.note else None
                if head:
                    good = known_word(cut[1] + head[0], vocabulary) or known_word(cut[1], vocabulary) and known_word(head[0], vocabulary)
                    whole, halves = whole + good, halves + (not good)
        for page in self.rows:
            run = 0
            for r in page:
                gaps = sum(1 for a, b in _pairs(r) if a - b > (r.size or 20) * 2.6)
                run = run + 1 if gaps else 0
                table = max(table, run)
            foreign += sum(hebrew(r.text) > 8 and bool(re.search(r"(?<![A-Za-z])[a-z]{2,}(?![A-Za-z])", r.text)) for r in page)
            pairs = [p for r in page for t in [re.findall("[א-ת]+", r.text)] for p in zip(t, t[1:])]
            if len(pairs) > 40:
                flow.append(sum(f"{a} {b}" in vocabulary for a, b in pairs) / len(pairs))
        return {"words": len(words), "unsure": sum(w.sure < 70 for w in words) / max(1, len(words)),
                "unknown": len(unknown) / max(1, len(words)), "table": table, "flow": min(flow, default=1.0), "examples": unknown,
                "halves": halves, "cuts": whole + halves, "mixed": mixed, "lines": lines, "foreign": foreign, "lost": len(self.lost), "numbers": len(self.numbers),
                "flows": [round(x, 2) for x in flow]}


def _pairs(row: Row):
    by = sorted(row.words, key=lambda w: -w.x1)
    return [(a.x0, b.x1) for a, b in zip(by, by[1:])]


def known_word(text: str, vocabulary: frozenset[str]) -> bool:
    parts = [w for w in re.findall("[א-ת]+", text) if len(w) > 1]
    return all(w in vocabulary or len(w) > 3 and w[0] in "ובהלמשכ" and (w[1:] in vocabulary or len(w) > 4 and w[1] in "הבלמשכ" and w[2:] in vocabulary)
               for w in parts)


@lru_cache
def vocabulary() -> frozenset[str]:
    """The words, and the pairs of neighbouring words, that stand twice or more in the texts that are not recognised."""
    found: Counter = Counter()
    for folder in ("laws", "regulations", "treaties", "extension-orders"):
        for path in sorted((ROOT / folder / "israel").glob("*.md")):
            text = path.read_text(encoding="utf-8")
            if f"\n{MARK}\n" not in text[:3000]:
                words = re.findall("[א-ת]+", _POINTS.sub("", text))
                found.update(words)
                found.update(f"{a} {b}" for a, b in zip(words, words[1:]))
    return frozenset(w for w, n in found.items() if n > 1)


def against(d: dict, body: str) -> str:
    """Why a text is not shown; empty when nothing speaks against it. The limits were set by comparing pages with the scans."""
    articles = [int(n) for n in re.findall(r"^(?:#+ |\s*- \*\*)סעיף (\d+)", body, re.M)]
    jumps = sum(b not in (a + 1, 1) for a, b in zip([0, *articles], articles))
    bare = len(re.findall(r"^#+ סעיף *$", body, re.M))
    if d["unsure"] > 0.015:
        return f"{d['unsure']:.1%} of the words read with doubt"
    if d["unknown"] > 0.12:
        return f"{d['unknown']:.1%} unknown words"
    if d["cuts"] > 4 and d["halves"] / d["cuts"] > 0.25:
        return f"{d['halves']} of {d['cuts']} words cut at the end of a line do not join"
    if d["mixed"] > d["lines"] * 0.004:
        return "columns read as one"
    if d["foreign"] > d["lines"] * 0.03:
        return "words of the other language inside the lines"
    if d["table"] > 8 or d["numbers"] > 3:
        return "a table"
    if d["lost"]:
        return "a strip at the edge that may be a column"
    if bare > 1:
        return f"{bare} articles without a number"
    if len(articles) > 3 and jumps > max(1, len(articles) * 0.05):
        return f"{jumps} jumps in the numbers of {len(articles)} articles"
    return ""


def read(collection: str, name: str) -> list[dict] | None:
    path = KEPT / collection / f"{name}.json.gz"
    return json.loads(gzip.decompress(path.read_bytes())) if path.exists() else None


def body_of(pages: list[dict], make, render) -> str:
    """The text of a scanned file, or Unsupported. `make` makes a paragraph and `render` the page from a list of them."""
    scan = Scan(pages, vocabulary())
    items = scan.paragraphs(make, vocabulary())
    if sum(hebrew(p.text) for p in items) < 300:
        raise Unsupported("no Hebrew text")
    body = render(items)
    if reason := against(scan.doubts(vocabulary()), body):
        raise Unsupported(reason)
    return body
