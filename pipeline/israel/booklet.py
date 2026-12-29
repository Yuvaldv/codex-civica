#!/usr/bin/env python3
"""A first draft of a law from the scanned booklet of ספר החוקים, for correcting by hand (see original_laws.py).

  python pipeline/israel/booklet.py 2000256 --from "חוק הסדרים" --to "חוק לתיקון פקודת"
  python pipeline/israel/booklet.py 2000256 --lines   # the lines with their place on the page

A booklet has the text in one column, the titles of the sections in the margin and footnotes below. The words come
from Google Vision (`data/ocr/israel/laws`). The indents tell what is inside what. A draft is close to the text, not
the text: margin titles, tables and the marks (1) and (א) go wrong, and each page has to be compared with the image.
"""
from __future__ import annotations

import argparse
import gzip
import json
import re
import statistics
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OCR = ROOT / "data" / "ocr" / "israel" / "laws"
_NUMBER = re.compile(r"\.?\s?(\d{1,3}[א-ת]{0,2}\d?)\s?\.?$")
_NOTE = re.compile(r"[\W\d]{0,5}(?:ס[\"י]{1,2}ח |נתקבל |התקבל |דיני מדינת |ק\"ת |ע\"ר )")
_MARK = re.compile(r'^("?)\(([א-ת]{1,2}\d?|\d{1,2}[א-ת]?\d?)\)\s*')


def clean(words: list[list]) -> str:
    s = "".join(w[0] + (" " if w[6] in (" ", "\n") else "") for w in words)
    s = re.sub(r"\s+", " ", s).strip()
    s = re.sub(r"([(\[]) ", r"\1", s)
    s = re.sub(r" ([).,;:!?\]])", r"\1", s)
    s = re.sub(r"(?<=[א-ת]) '", "'", s)
    s = re.sub(r"(?<=[,;:)])(?=[א-ת])", " ", s)
    s = re.sub(r"(?<=\d)(?=[א-ת]{2})", " ", s)
    s = re.sub(r"(?: [-–—]){1,3}(?= |$)", " –", s)
    s = re.sub(r"% (\d+(?:\.\d+)?)(?![\d.])", r"\1%", s)
    return re.sub(r"(\d+)[ ]?\((?=[א-ת\d]{1,2}\))", r"\1(", s)


def lines(page: dict) -> list[dict]:
    out: list[dict] = []
    for w in sorted((w for w in page["words"] if w[0].strip()), key=lambda w: (w[2] + w[4]) / 2):
        y = (w[2] + w[4]) / 2
        for r in reversed(out[-4:]):
            if abs(r["y"] - y) < 18:
                r["w"].append(w)
                r["y"] = statistics.mean((a[2] + a[4]) / 2 for a in r["w"])
                break
        else:
            out.append({"y": y, "w": [w]})
    for r in out:
        r["w"].sort(key=lambda w: -w[3])
    return out


def straight(page: dict) -> dict:
    """The page turned back, if it was scanned a little crooked."""
    slopes = [((b[2] + b[4]) - (a[2] + a[4])) / 2 / (b[1] - a[1]) for a, b in zip(page["words"], page["words"][8:])
              if a[7] == b[7] and a[1] - b[1] > 500 and abs(b[2] + b[4] - a[2] - a[4]) < 160]
    slope = statistics.median(slopes) if len(slopes) > 5 else 0
    turned = []
    for w in page["words"]:
        by = slope * (w[1] + w[3] - page["w"]) / 2
        across = slope * (w[2] + w[4] - page["h"]) / 2
        turned.append([w[0], w[1] + across, w[2] - by, w[3] + across, w[4] - by, *w[5:]])
    return {**page, "words": turned}


def column(page: dict, rows: list[dict]) -> tuple[float, float]:
    """The left and right edge of the text: most full lines end at the one and most sections begin at the other."""
    if "column" in page:
        return page["column"]
    runs = []
    for r in rows:
        run = [r["w"][0]]
        for w in r["w"][1:]:
            if run[-1][1] - w[3] > 60:
                runs.append((r["y"], run))
                run = []
            run.append(w)
        runs.append((r["y"], run))
    long = [(run[-1][1], run[0][3]) for _, run in runs if run[0][3] - run[-1][1] > page["w"] * 0.3]
    near = lambda values, v: sum(abs(x - v) < 14 for x in values)  # noqa: E731
    lefts = [a for a, _ in long]
    left = max(lefts, key=lambda v: near(lefts, v))
    numbers = []
    for r in rows:
        for a, b in zip(r["w"], [*r["w"][1:], None]):
            pair = a[0] + (b[0] if b and a[1] - b[3] < 14 else "")
            if re.fullmatch(r"\.\d{1,2}|\d{1,2}\.", pair) and page["w"] * 0.6 < a[3] - left < page["w"] * 0.86:
                numbers.append(a[3])
    rights = [b for _, b in long]
    right = max(numbers, key=lambda v: near(numbers, v)) if numbers else max(rights, key=lambda v: near(rights, v))
    return left, right


def read(pages: list[dict]) -> list[dict]:
    """The lines of the text with their indent; `title` is what stands in the margin beside the line."""
    out = []
    for n, page in enumerate(pages, 1):
        if len(page["words"]) < 30:
            continue
        page = straight(page)
        rows = lines(page)
        left, right = column(page, rows)
        side: list[list] = []
        body: list[dict] = []
        for r in rows:
            margin = [w for w in r["w"] if w[1] > right - 12 or w[3] < left + 8 and w[3] - w[1] > 25]
            inside = [w for w in r["w"] if w not in margin]
            if margin:
                if side and r["y"] - side[-1][1] < 75:
                    side[-1][2] += " " + clean(margin)
                    side[-1][1] = r["y"]
                else:
                    side.append([r["y"], r["y"], clean(margin)])
            if inside:
                body.append({"page": n, "y": r["y"], "indent": round(right - inside[0][3]), "words": inside, "end": inside[-1][1] - left,
                             "h": statistics.median(w[4] - w[2] for w in inside)})
        for y, _, text in side:
            if beside := [b for b in body if abs(b["y"] - y) < 32]:
                beside[0]["title"] = text
            else:
                body.append({"page": n, "y": y, "indent": 0, "words": [], "stray": text, "end": 0, "h": 0})
        body.sort(key=lambda b: b["y"])
        for a, b in zip([None, *body], body):
            b["gap"] = a is None or b["y"] - a["y"] > 77
            b["text"] = clean(b["words"])
        out += body
    return out


def scan(law_id: str) -> list[dict]:
    return json.loads(gzip.decompress((OCR / f"{law_id}.json.gz").read_bytes()))


def draft_of(pages: list[dict]) -> None:
    for b in read(pages):
        print(("\n" if b["gap"] else "") + f"{b['page']}/{b['y']:.0f} {b['indent']:5d} {b['text']}"
              + (f"   [[{b['title']}]]" if "title" in b else "") + (f"   STRAY {b['stray']}" if "stray" in b else ""))


def body(pages: list[dict], first: str, after: str | None, page: int) -> str:
    """The text from the line that begins with `first`, on `page` or later, up to the one that begins with `after`."""
    rows = read(pages)
    rows = [r for r in rows if r["text"] and not re.search(r"ספר ה?חוקים ?\d{3,4},", r["text"] + r.get("title", ""))]
    start = next(i for i, r in enumerate(rows) if r["page"] >= page and r["text"].startswith(first))
    stop = next((i for i, r in enumerate(rows) if i > start and after and r["text"].startswith(after)), len(rows))
    paragraphs: list[dict] = []
    notes: list[str] = []
    tall = max(r["y"] for r in rows)
    below = None  # the page whose footnotes have begun
    for r in rows[start:stop]:
        if below != r["page"] and r["y"] > tall * 0.45 and _NOTE.match(r["text"]):
            below = r["page"]
        if below == r["page"]:
            if _NOTE.match(r["text"]) or not notes:
                notes.append(r["text"])
            else:
                notes[-1] += " " + r["text"]
            continue
        text, last = r["text"], paragraphs[-1] if paragraphs else None
        text = re.sub(r"^\.(\d+)(?=[ (])", r"\1.", text)
        starts = bool(_MARK.match(text) or re.match(r'"?\d{1,3}[א-ת]{0,2}\d?\. ?', text) and "title" in r)
        if last is None or r["gap"] and not (last["page"] != r["page"] and not starts and not re.search(r"[.;:]\"?$", last["text"])) or starts \
                or last["centred"]:
            centred = r["indent"] > 60 and r["end"] > 60 and abs(r["indent"] - r["end"]) < 260 and not starts
            paragraphs.append({"text": text, "indent": r["indent"], "title": r.get("title"), "page": r["page"], "centred": centred, "y": r["y"]})
        else:
            last["text"] += " " + text
            last["page"] = r["page"]
            if r.get("title"):
                last["title"] = f"{last['title'] or ''} {r['title']}".strip()
    out, depths = [], []
    for p in paragraphs:
        text = p["text"]
        if p["centred"]:
            out.append(f"## {text}")
        elif m := re.match(r"(\d{1,2})\. ?(.*)", text, re.S) if p["title"] else None:
            out.append(f"## {m[1]}\\. {p['title']}")
            out.append("- " + _MARK.sub(lambda m: f"{m[1]}**({m[2]})** ", m[2]))
            depths = [0]
        else:
            if p["title"]:
                out.append(f"  - **[{p['title']}]**")
            depth = p["indent"]
            while depths and depths[-1] > depth - 50 and len(depths) > 1:
                depths.pop()
            if not depths or depth > depths[-1] + 50:
                depths.append(depth)
            level = len(depths) - 1
            out.append("  " * level + "- " + _MARK.sub(lambda m: f'{m[1]}**({m[2]})** ', text))
    if notes:
        out += ["## הערות שוליים"] + [f"- {n}" for n in notes]
    text = "\n".join(out)
    text = re.sub(r"(תש[א-ת\"]{1,4}-)(\d{1,2})((?:19|20)\d\d)(?!\d)", r"\1\3<sup>\2</sup>", text)
    return text


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("law")
    parser.add_argument("--from", dest="first", default="חוק", help="how the title of the law begins")
    parser.add_argument("--to", dest="after", help="how the title of the next law begins")
    parser.add_argument("--page", type=int, default=1, help="the page where the law begins")
    parser.add_argument("--lines", action="store_true")
    args = parser.parse_args()
    if args.lines:
        draft_of(scan(args.law))
    else:
        print(body(scan(args.law), args.first, args.after, args.page))
