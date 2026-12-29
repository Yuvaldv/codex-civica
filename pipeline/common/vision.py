"""Reads scanned pages with Google Cloud Vision. Every page is paid for, so each answer is kept and never asked for again.

The key is not here: it is a network secret of the cloud environment, added to the requests to vision.googleapis.com.

What is kept of a page: {"w", "h", "words": [[text, x0, y0, x1, y1, certainty in percent, what follows, paragraph], ...]}
in the order in which Vision read them. What follows: "" nothing, " " a space, "-" a word cut at the end of the line,
"\\n" the end of the line. "turn" is there if the text stands on its side (degrees, clockwise).
"""
from __future__ import annotations

import base64
import gzip
import json
import subprocess
import tempfile
import threading
import time
import urllib.error
import urllib.request
from collections import Counter
from pathlib import Path

URL = "https://vision.googleapis.com/v1/images:annotate"
LONG_SIDE = 3300  # pixels: about 280 dpi for A4
_BREAKS = {"SPACE": " ", "SURE_SPACE": " ", "EOL_SURE_SPACE": "\n", "LINE_BREAK": "\n", "HYPHEN": "-"}


class Budget:
    """Stops before more than `pages` are paid for, counted over all runs in a small file."""

    def __init__(self, path: Path, pages: int):
        self.path, self.pages, self.lock = path, pages, threading.Lock()

    def take(self, n: int) -> None:
        with self.lock:
            used = int(self.path.read_text()) if self.path.exists() else 0
            if used + n > self.pages:
                raise RuntimeError(f"{used} pages were read already: {n} more would pass the limit of {self.pages}")
            self.path.write_text(str(used + n))


def _ask(images: list[bytes], languages: list[str]) -> list[dict]:
    body = json.dumps({"requests": [{
        "image": {"content": base64.b64encode(i).decode()}, "features": [{"type": "DOCUMENT_TEXT_DETECTION"}],
        "imageContext": {"languageHints": languages}} for i in images]}).encode()
    for wait in (5, 20, 60, None):
        try:
            request = urllib.request.Request(URL, body, {"Content-Type": "application/json"})
            with urllib.request.urlopen(request, timeout=180) as answer:
                return json.load(answer)["responses"]
        except urllib.error.HTTPError as e:
            if wait is None or e.code not in (429, 500, 502, 503, 504):
                raise RuntimeError(f"{e.code} {e.read()[:300]!r}") from None
        except OSError:
            if wait is None:
                raise
        time.sleep(wait)
    raise AssertionError("unreachable")


def compact(answer: dict) -> dict:
    if "error" in answer:
        raise RuntimeError(str(answer["error"])[:300])
    pages = answer.get("fullTextAnnotation", {}).get("pages", [])
    if not pages:
        return {"w": 0, "h": 0, "words": []}
    words, turns, paragraph = [], Counter(), 0
    for block in pages[0].get("blocks", []):
        for p in block.get("paragraphs", []):
            for w in p["words"]:
                text = "".join(s["text"] for s in w["symbols"])
                at = [(v.get("x", 0), v.get("y", 0)) for v in w["boundingBox"]["vertices"]]
                dx, dy = at[1][0] - at[0][0], at[1][1] - at[0][1]
                turns[(0 if dx > 0 else 180) if abs(dx) >= abs(dy) else (90 if dy > 0 else 270)] += len(text)
                kind = w["symbols"][-1].get("property", {}).get("detectedBreak", {}).get("type", "")
                xs, ys = zip(*at)
                words.append([text, min(xs), min(ys), max(xs), max(ys), round(100 * w.get("confidence", 0)), _BREAKS.get(kind, ""), paragraph])
            paragraph += 1
    turn = turns.most_common(1)[0][0] if turns else 0
    return {"w": pages[0]["width"], "h": pages[0]["height"], **({"turn": turn} if turn else {}), "words": words}


def read_pdf(pdf: Path, kept: Path, budget: Budget, languages: list[str], batch: int = 6) -> list[dict]:
    """The pages of the file, from what was kept or else from Vision."""
    if kept.exists():
        return json.loads(gzip.decompress(kept.read_bytes()))
    with tempfile.TemporaryDirectory() as folder:
        subprocess.run(["pdftoppm", "-gray", "-jpeg", "-jpegopt", "quality=80", "-scale-to", str(LONG_SIDE), pdf, f"{folder}/p"],
                       check=True, capture_output=True)
        images = [p.read_bytes() for p in sorted(Path(folder).glob("p-*.jpg"))]
    budget.take(len(images))
    pages: list[dict] = []
    for i in range(0, len(images), batch):
        pages += [compact(a) for a in _ask(images[i:i + batch], languages)]
    if len(pages) != len(images):
        raise RuntimeError("an answer is missing")
    kept.parent.mkdir(parents=True, exist_ok=True)
    part = kept.with_suffix(".part")
    part.write_bytes(gzip.compress(json.dumps(pages, ensure_ascii=False, separators=(",", ":")).encode(), 9, mtime=0))
    part.replace(kept)
    return pages
