#!/usr/bin/env python3
"""The pages of a digital file of ספר החוקים in the form that `booklet.py` reads, letter by letter as they stand.

  python pipeline/israel/digital.py file.pdf --from "חוק עידוד" [--to "חוק פיצויי"] [--page N] [--lines]

The layer of text in these files gives numbers, brackets and columns in changing order. The place of every letter on
the page does not change, so the lines are put together from the places. Text outside the page's edge is left out: the
files carry leftovers of other pages there.
"""
from __future__ import annotations

import argparse
import re
import statistics
import sys
import unicodedata
from collections import Counter
from pathlib import Path

import pdfplumber

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from israel import booklet, glyphs  # noqa: E402

glyphs.use()

UNKNOWN = "�"  # a digit that the file does not name; to be read from the image
SCALE = 2306 / 481.89  # the size of a page as Vision gave it
_SWAP = str.maketrans("()[]{}<>", ")(][}{><")
_LTR = re.compile(r"[0-9A-Za-z�](?:[0-9A-Za-z�.,/:%&'+-]*[0-9A-Za-z%�])?")


def _logical(word: str) -> str:
    return _LTR.sub(lambda m: m[0][::-1], word)


def _mended(chars: list[dict]) -> list[dict]:
    """Some files give the full stop and one or two digits as a letter or as nothing; their width tells what they are."""
    widths = Counter(round((c["x1"] - c["x0"]) / (c["size"] or 1), 2) for c in chars if c["text"].isdigit() and "Hadasa" in c["fontname"])
    if not widths:
        return chars
    digit = widths.most_common(1)[0][0]
    out = []
    for c in chars:
        width = (c["x1"] - c["x0"]) / (c["size"] or 1)
        if "Hadasa" in c["fontname"] and (c["text"] == " " or "א" <= c["text"] <= "ת"):
            if width < 0.2 and c["text"] not in "ויןז":
                c = {**c, "text": "."}
            elif abs(width - digit) < 0.0045 and c["text"] != "י":
                c = {**c, "text": UNKNOWN}
        out.append(c)
    return out


def _once(chars: list[dict]) -> list[dict]:
    """A page can hold its text twice, for a left and for a right page, the one after the other: the first is kept."""
    text = "".join(c["text"][0] if c["text"] else " " for c in chars)
    size = 24
    first: dict[str, int] = {}
    shifts: Counter = Counter()
    for i in range(len(text) - size):
        j = first.setdefault(text[i:i + size], i)
        if j != i and i - j > size:
            shifts[i - j] += 1
    if not shifts or sum(shifts.values()) < 0.25 * len(text):
        return chars
    again = set()
    for i in range(len(text) - size):
        j = first[text[i:i + size]]
        same_line = abs(chars[i]["bottom"] - chars[j]["bottom"]) < 3 and shifts[i - j] >= 2
        if i - j > size and (shifts[i - j] >= 60 or same_line):  # elsewhere it can be the law that repeats itself
            again.update(range(i, i + size))
    return [c for i, c in enumerate(chars) if i not in again]


def _add_words(r: dict, words: list, swap: bool) -> None:
    run: list[dict] = []
    height = statistics.median(c["size"] for c in r["chars"])

    def close():
        if not run:
            return
        s = "".join(unicodedata.normalize("NFKC", c["text"]) for c in run)
        s = _logical(s.translate(_SWAP) if swap else s)
        if run[0].get("note"):
            s = f"<sup>{s}</sup>"
        x0, x1 = min(c["x0"] for c in run), max(c["x1"] for c in run)
        words.append([s, x0 * SCALE, (r["y"] - height) * SCALE, x1 * SCALE, r["y"] * SCALE, 100 if "Bold" in run[0]["fontname"] or run[0]["size"] > 11.4 else 99, "",
                      0 if run[0].get("note") else statistics.median(c["size"] for c in run)])
        run.clear()

    for c in sorted(r["chars"], key=lambda c: -(c["x0"] + c["x1"])):
        blank = not c["text"].strip("\ufeff \u00a0\u2009\u200f\t")
        if run and (blank or run[-1].get("note") != c.get("note") or run[-1]["x0"] - c["x1"] > 0.16 * c["size"]):
            if blank or run[-1]["x0"] - c["x1"] > 0.16 * c["size"]:
                close()
                if words:
                    words[-1][6] = " "
            else:
                close()
        if not blank:
            run.append(c)
    close()
    if words:
        words[-1][6] = "\n"


def page(pdf_page) -> dict:
    chars = [c for c in _once(_mended(pdf_page.chars)) if 0 <= c["x0"] and c["x1"] <= pdf_page.width + 1 and 0 <= c["top"] < pdf_page.height]
    lines: list[dict] = []
    for c in sorted((c for c in chars if c["size"] >= 7), key=lambda c: c["bottom"]):
        for line in lines[-3:]:
            if abs(line["y"] - c["bottom"]) < 3.2:
                line["chars"].append(c)
                break
        else:
            lines.append({"y": c["bottom"], "chars": [c]})
    for c in (c for c in chars if c["size"] < 7 and c["text"].strip()):  # the marks of footnotes
        near = min(lines, key=lambda r: abs((r["y"] - 6.5) - (c["top"] + c["bottom"]) / 2), default=None)
        if near and abs(near["y"] - 6.5 - (c["top"] + c["bottom"]) / 2) < 8:
            near["chars"].append({**c, "note": True})
    text = "".join(c["text"] for r in lines for c in sorted(r["chars"], key=lambda c: -c["x1"]))
    swap = len(re.findall(r"\)[א-ת\d]{1,2}\(", text)) > len(re.findall(r"\([א-ת\d]{1,2}\)", text))
    # The titles stand in the margin at the right on some pages and at the left on others.
    body = [c for r in lines for c in r["chars"] if c["size"] > 9.2 and c["text"].strip("\ufeff \u00a0")]
    at_right = sum(c["x0"] > 378 for c in body) < 0.04 * len(body)
    left, right = (42.5, 377.5) if at_right else (104.5, 439.5)
    inside = lambda c: left - 2 < (c["x0"] + c["x1"]) / 2 < right + 2  # noqa: E731
    words = []
    for r in lines:
        if statistics.median([c["size"] for c in r["chars"] if inside(c)] or [0]) > 9.5:  # a title of the other copy
            within = lambda c: left + 1 < (c["x0"] + c["x1"]) / 2 < right - 1  # noqa: E731  (a title in the margin comes close)
            r["chars"] = [c for c in r["chars"] if not within(c) or c["size"] > 9.2 or c.get("note")]
        _add_words(r, words, swap)
    return {"column": (left * SCALE, right * SCALE), "w": pdf_page.width * SCALE, "h": pdf_page.height * SCALE, "words": words}


def pages(file: str | Path) -> list[dict]:
    with pdfplumber.open(file) as pdf:
        return [page(p) for p in pdf.pages]


_SECTION = re.compile(r'"?(\d{1,3}(?: ?[א-ת�]{1,2}\d?)?)\. ?(?=[(א-ת"])')
_LOOSE = re.compile(r"(\d ?\d{0,2})(?:\. ?| (?=[א-ת])|(?=\([א-ת]\)))(?=[(א-ת\"])")
_MARK = booklet._MARK
_SIGNED = re.compile(r"(?:<sup>.{1,3}</sup> ?)?(?:בנימין נתניהו|אהוד אולמרט|אריאל שרון|נפתלי בנט|יאיר לפיד)")
_RUNNING = re.compile(r"ק\"ת[-– ]{1,2}חש\"?ם \d+, |ספר ה?חוקים –? ?\d{4}|^\d{3,4}$|^(?!.*[;,] ?$).{0,60}\d{1,2}\.\d{1,2}\.(?:19|20)\d\d(?: \d{1,4})?$|דוקסנטר|מחלקת רשומות|ISSN|הודפס במדפיס|^_{5,}")


def paragraphs(pages: list[dict]) -> list[dict]:
    """{page, indent, text, section, title}: `section` is the number of the section that begins here."""
    out: list[dict] = []
    number = 0  # of the last section
    for n, p in enumerate(pages, 1):
        left, right = p["column"]
        titles: list[tuple[float, str]] = []
        body = []
        usual = statistics.median([w[7] for w in p["words"] if w[7] and left < (w[1] + w[3]) / 2 < right for _ in w[0]] or [0])
        rows = booklet.lines(p)
        small = lambda w: 0 < w[7] < 0.88 * usual  # noqa: E731
        within = lambda r: [w for w in r["w"] if left < (w[1] + w[3]) / 2 < right]  # noqa: E731
        # The footnotes are the lines in small letters at the end of the page.
        foot = 9e9
        for r in reversed(rows):
            if not within(r) or _RUNNING.search(booklet.clean(r["w"])):
                continue
            if not any(small(w) for w in within(r)) or sum(small(w) for w in within(r)) < 0.5 * sum(w[7] > 0 for w in within(r)):
                break
            foot = r["y"]
        for r in rows:
            margin = [w for w in r["w"] if not left < (w[1] + w[3]) / 2 < right]
            # small letters above the footnotes are what is left of another copy of the page
            inside = [w for w in within(r) if not small(w)]
            if margin:
                titles.append((r["y"], booklet.clean(margin)))
            if inside and r["y"] < foot - 1:
                text = booklet.clean(inside)
                if body and re.fullmatch(r"\d{1,3}\.?", text) and r["y"] - body[-1]["y"] < 26:  # the number stands a little lower than its text
                    body[-1]["text"], body[-1]["indent"] = f"{text.rstrip('.')}. {body[-1]['text']}", round(right - inside[0][3])
                    continue
                body.append({"page": n, "y": r["y"], "indent": round(right - inside[0][3]), "end": round(inside[-1][1] - left), "text": text,
                             "bold": sum(w[5] == 100 for w in inside) > len(inside) / 2})
        body.sort(key=lambda b: b["y"])
        starts, notes = [], False
        for b in body:
            if _RUNNING.search(b["text"]):
                continue
            m = _SECTION.match(b["text"]) if b["indent"] < 60 else None
            loose = None
            if not m and b["indent"] < 60 and (loose := _LOOSE.match(b["text"])) and (given := loose[1].replace(" ", "")) and str(number + 1) in (given, given[::-1]):
                m = loose  # the file can give its digits the wrong way round
            if m:
                number = number + 1 if m is loose else int(re.match(r"\d+", m[1])[0])
            last = out[-1] if out else None
            b["section"] = str(number) if m and m is loose else m[1].replace(" ", "") if m else None
            if m:
                b["text"] = b["text"][m.end():]
                starts.append(b)
            step = b["y"] - body[body.index(b) - 1]["y"] if body.index(b) else 60
            if b["text"].startswith(("<sup>*", "* התקבל", "<sup>1</sup> ס", "<sup>1</sup> ד")) or notes and step < 100:
                foot = b["y"] if not notes else foot
                notes = True
                continue
            notes = False
            ended = last is None or re.search(r'[.;:–]"?;?"?(?:<sup>.*</sup>)?$', last["text"])
            centred = b["bold"] and not m
            new = (last is None or m or _MARK.match(b["text"]) and (ended or step > 69) or centred != last["centred"]
                   or ended and (b["indent"] < last["rest"] - 25 or last["end"] > 60 and b["text"].startswith('"') or last["rest"] < b["indent"] - 25
                                 and last["lines"] > 1))
            if new:
                out.append({**b, "centred": centred, "rest": b["indent"], "lines": 1, "title": ""})
                if m:
                    starts[-1] = out[-1]
            else:
                last["text"] += " " + b["text"]
                last["end"], last["rest"] = b["end"], b["indent"]
                last["lines"] += 1
        above, held = -99, None  # the line of the margin above this one, and the section that it belongs to
        for y, text in titles:
            text = re.sub(r" ?(?<!\d)\d{3,4}$| ?המחיר .*| ?ספר החוקים \d+.*", "", text)
            if text.startswith("<sup>") or y > foot + 20:
                continue
            level = next((b for b in starts if abs(b["y"] - y) <= 25), None)
            if level or y - above > 72:  # a title can also begin a line above its section
                held = level or next((b for b in starts if 0 < b["y"] - y <= 90), None) or next((b for b in reversed(starts) if b["y"] < y), None)
            above = y
            if held:
                held["title"] = ((held.get("title") or "") + " " + text).strip()
    return out


def body(pages: list[dict], first: str, after: str | None = None, page: int = 1) -> str:
    """A draft of the law in the form of `data/missing/laws`."""
    rows = paragraphs(pages)
    start = next(i for i, r in enumerate(rows) if r["page"] >= page and r["centred"] and first in r["text"])
    stop = next((i for i, r in enumerate(rows) if i > start and after and r["text"].startswith(after)), len(rows))
    out, depths = [], [0]
    for r in rows[start + 1:stop]:
        if _SIGNED.match(r["text"]):
            break
        mark = _MARK.sub(lambda m: f"{m[1]}**({m[2]})** ", r["text"])
        if r["section"]:
            out.append(f"\n## {r['section']}\\. {r['title']}\n\n- {mark}")
            depths = [100]
        elif r["centred"]:
            out.append(f"\n## {r['text']}\n")
        else:
            while len(depths) > 1 and depths[-1] > r["indent"] - 50:
                depths.pop()
            if r["indent"] > depths[-1] + 50:
                depths.append(r["indent"])
            out.append("  " * (len(depths) - 1) + "- " + mark)
    return "\n".join(out)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("file")
    parser.add_argument("--from", dest="first", default="חוק")
    parser.add_argument("--to", dest="after")
    parser.add_argument("--page", type=int, default=1)
    parser.add_argument("--lines", action="store_true")
    args = parser.parse_args()
    if args.lines:
        booklet.draft_of(pages(args.file))
    else:
        print(body(pages(args.file), args.first, args.after, args.page))
