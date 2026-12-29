"""Characters by the shape that the font draws, for files whose table of characters is wrong.

Some digital files of the gazette name a digit or a full stop as a letter, a space or a quotation mark. The shape is
right on the page. data/gazette/glyphs.json holds the shapes of the gazette's font (a hash of the outline) and what
they are: the character that nearly all the files give for them.

  python pipeline/israel/glyphs.py folder    # makes the table again from the PDF files in a folder
"""
from __future__ import annotations

import hashlib
import json
import struct
import sys
from collections import Counter, defaultdict
from functools import cache
from pathlib import Path

from pdfminer.pdffont import PDFCIDFont, PDFUnicodeNotDefined
from pdfminer.pdfinterp import PDFResourceManager
from pdfminer.pdfpage import PDFPage
from pdfminer.pdftypes import resolve1, stream_value

TABLE = Path(__file__).resolve().parents[2] / "data" / "gazette" / "glyphs.json"


@cache
def table() -> dict[str, str]:
    return json.loads(TABLE.read_text(encoding="utf-8")) if TABLE.exists() else {}


def shapes(font: bytes) -> dict[int, str]:
    """{number of the glyph: hash of its outline} of a TrueType font."""
    count = struct.unpack(">H", font[4:6])[0]
    at = {font[i:i + 4]: struct.unpack(">II", font[i + 8:i + 16]) for i in range(12, 12 + 16 * count, 16)}
    if not {b"glyf", b"loca", b"head"} <= at.keys():
        return {}
    long = struct.unpack(">h", font[at[b"head"][0] + 50:at[b"head"][0] + 52])[0]
    start, size = at[b"loca"]
    places = (struct.unpack(f">{size // 4}I", font[start:start + size // 4 * 4]) if long else
              [2 * p for p in struct.unpack(f">{size // 2}H", font[start:start + size // 2 * 2])])
    glyf = at[b"glyf"][0]
    return {i: hashlib.md5(font[glyf + a:glyf + b]).hexdigest()[:12] for i, (a, b) in enumerate(zip(places, places[1:])) if b > a}


def of_font(spec: dict) -> dict[int, str]:
    """The shapes of a font of the file, by the code that the text uses."""
    below = resolve1(resolve1(resolve1(spec).get("DescendantFonts", [{}]))[0])
    file = (resolve1(below.get("FontDescriptor")) or {}).get("FontFile2")
    if not file or getattr(resolve1(below.get("CIDToGIDMap")), "rawdata", None) is not None:
        return {}  # the codes are not the numbers of the glyphs
    try:
        return shapes(stream_value(file).get_data())
    except struct.error:
        return {}


_get_font = PDFResourceManager.get_font


def _font_with_shapes(self, objid, spec):
    font = _get_font(self, objid, spec)
    # The manager calls itself for the font below; only the font above it says which that is.
    if isinstance(font, PDFCIDFont) and "DescendantFonts" in resolve1(spec) and not hasattr(font, "by_shape"):
        font.by_shape = {code: table()[s] for code, s in of_font(spec).items() if s in table()}
        given = font.to_unichr
        font.to_unichr = lambda code: font.by_shape.get(code) or given(code)
    return font


def use() -> None:
    """From here on every file is read by the shapes that the table knows."""
    PDFResourceManager.get_font = _font_with_shapes


def main() -> None:
    votes: dict[str, Counter] = defaultdict(Counter)
    for path in sorted(Path(sys.argv[1]).glob("*.pdf")):
        manager, seen = PDFResourceManager(), set()
        with path.open("rb") as f:
            for page in PDFPage.get_pages(f):
                for ref in (resolve1(resolve1(page.resources).get("Font")) or {}).values():
                    if getattr(ref, "objid", None) in seen:
                        continue
                    seen.add(getattr(ref, "objid", None))
                    font = _get_font(manager, None, resolve1(ref))
                    if isinstance(font, PDFCIDFont) and "Hadasa" in str(font.fontname):
                        for code, shape in of_font(ref).items():
                            try:
                                votes[shape][font.to_unichr(code)] += 1
                            except PDFUnicodeNotDefined:
                                pass
    known = {}
    for shape, given in ((s, g) for s, g in votes.items() if g):
        (best, n), *_ = given.most_common()
        if best == " " and given["."]:  # a space has no shape
            best = "."
        if best.strip() and (n >= 3 or best == "."):
            known[shape] = best
        if len(given) > 1:
            print(shape, best, dict(given))
    TABLE.write_text(json.dumps(dict(sorted(known.items(), key=lambda x: x[1])), ensure_ascii=False, indent=0) + "\n", encoding="utf-8")
    print(len(known), "shapes")


if __name__ == "__main__":
    main()
