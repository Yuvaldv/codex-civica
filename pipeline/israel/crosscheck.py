#!/usr/bin/env python3
"""Compares the laws on the site with what the Knesset published. It reports and changes nothing.

  python pipeline/israel/crosscheck.py [id ...]     default: every law; run official.py first

There is no official consolidated text, so a law is compared with all of its publications together. Every word
should stand in one of them among the same neighbours. What does not is put in a class:

  spelling   the same word in fuller or shorter spelling
  scan       the official file is a scan, and its text has a slip of recognition here
  amended    the words are in another publication of the law: an amendment replaced them
  seam       the words are there, with other neighbours: two publications meet
  differs    the official text has another word here
  missing    the official text has a word more here
  number     the official text has another number here
  not_found  the words are in none of the files
  no_file    the same, in a law that has publications without a file

The classes from "differs" to "not_found" are findings, for a person to look at: nothing is corrected here. In a section that
was amended, a number that differs or a word that is gone is what an amendment does, and is counted as "amended".
Latin words are left out: they come in changing order. What the check cannot see: an amendment that the site missed.
"""
from __future__ import annotations

import json
import re
import sys
import unicodedata
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from common import law_model  # noqa: E402
from israel import official  # noqa: E402

REPORT = official.laws.ROOT / "data" / "raw" / "israel" / "crosscheck.json"
PUBLISHED = official.laws.ROOT / "data" / "crosscheck" / "israel.json"  # what the site shows
FINDINGS = ("differs", "missing", "number", "not_found")
FIRST_DIGITAL = (16, 299900)  # the Knesset and the number of the file from which they are no longer scans

_MARKS = re.compile("[\u200e\u200f\u202a-\u202e\u2066-\u2069\u0591-\u05bd\u05bf-\u05c7\u00ad\"'״׳`´“”‘’]")
_TOKEN = re.compile(r"[א-ת]+|[a-zA-Z]+|\d+")


@dataclass
class Text:
    """The words of a text. Numbers and single letters are kept apart, before the word that they precede:
    a file gives them in changing order, with numbers of footnotes between them."""
    words: list[str] = field(default_factory=list)
    numbers: list[list[str]] = field(default_factory=lambda: [[]])
    line: list[int] = field(default_factory=list)


def read(lines: list[str], ours: set[str] | None = None) -> Text:
    out = Text()
    for n, line in enumerate(lines):
        for token in _TOKEN.findall(_MARKS.sub("", unicodedata.normalize("NFKC", line)).replace("־", "-")):
            if "A" <= token[0] <= "z":
                continue
            if token.isdigit() or len(token) == 1:
                out.numbers[-1].append(token)
                continue
            # In a justified line the last letter may come first.
            if ours and token not in ours and token[1:] + token[0] in ours:
                token = token[1:] + token[0]
            out.words.append(token)
            out.line.append(n)
            out.numbers.append([])
    return out


class File:
    def __init__(self, url: str, orders: list[Text]):
        self.url, self.orders = url, orders
        numbers = [int(x) for x in re.findall(r"\d+", url)]
        self.scan = (numbers[0], numbers[-1]) < FIRST_DIGITAL
        self.pairs = [defaultdict(list) for _ in orders]
        for text, pairs in zip(orders, self.pairs):
            for i, pair in enumerate(zip(text.words, text.words[1:])):
                pairs[pair].append(i)
        self.triples = {t for text in orders for t in zip(text.words, text.words[1:], text.words[2:])}
        self.words = {w for text in orders for w in text.words}
        self.run_together = " ".join("".join(text.words) for text in orders)

    def has(self, words: list[str]) -> bool:
        if len(words) == 1:
            return words[0] in self.words
        return any(text.words[i:i + len(words)] == words
                   for text, pairs in zip(self.orders, self.pairs) for i in pairs.get((words[0], words[1]), ()))


def distance(a: str, b: str) -> int:
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        last, row[0] = row[0], i
        for j, y in enumerate(b, 1):
            last, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, last + (x != y))
    return row[-1]


def bare(word: str) -> str:
    word = re.sub("^התש", "תש", word)
    return word[0] + re.sub("[וי]", "", word[1:-1]) + word[-1]


def _slip(ours: list[str], theirs: list[str], known: set[str], scan: bool) -> bool:
    a, b = "".join(ours), "".join(theirs)
    if sorted(a) == sorted(b):  # joined words, or a word that the file holds backwards
        return True
    if scan and any(w not in known for w in theirs):
        return distance(a, b) <= max(1, len(a) // 3)
    # In a scan a letter or two that differ are more likely the machine's mistake than the site's.
    return scan and len(ours) == len(theirs) and distance(a, b) <= max(1, len(a) // 4)


def _between(words: list[str], a: int, b: int, files: list[File]):
    """What the files have between the neighbours of words[a:b]: (file, words, order, position)."""
    left, right, size = tuple(words[a - 2:a]) if a > 1 else (), tuple(words[b:b + 2]), b - a
    for f in files:
        for text, pairs in zip(f.orders, f.pairs):
            w = text.words
            if left:
                for i in pairs.get(left, ()):
                    if len(right) == 2 or (right and size):
                        for gap in range(size + 5):
                            if tuple(w[i + 2 + gap:i + 2 + gap + len(right)]) == right:
                                yield f, w[i + 2:i + 2 + gap], text, i + 2
                                break
                    elif size:
                        yield f, w[i + 2:i + 2 + size], text, i + 2
            elif len(right) == 2 and size:
                for i in pairs.get(right, ()):
                    if i >= size:
                        yield f, w[i - size:i], text, i - size


def _classify(words: list[str], a: int, b: int, files: list[File], known: set[str]) -> tuple[str, str]:
    ours = words[a:b]
    options = list(_between(words, a, b, files))
    for f, theirs, *_ in options:
        if theirs == ours:
            return "same", ""
    for f, theirs, *_ in options:
        if len(theirs) == len(ours) and [bare(w) for w in theirs] == [bare(w) for w in ours]:
            return "spelling", " ".join(theirs)
    for f, theirs, *_ in options:
        if theirs and _slip(ours, theirs, known, f.scan):
            return "scan", " ".join(theirs)
    elsewhere = [f for f in files if f.has(ours)]
    sided = [(f, t) for f, t, *_ in options if t and a > 1 and b < len(words)]
    if sided:
        f, theirs = min(sided, key=lambda o: distance(" ".join(ours), " ".join(o[1])))
        return ("amended" if any(e is not f for e in elsewhere) else "differs"), " ".join(theirs)
    if elsewhere or all(any(w in f.words for f in files) for w in ours):
        return "seam", ""
    if any("".join(ours) in f.run_together for f in files):
        return "scan", ""
    # Each word may still be there in another spelling, or misread.
    heard = {bare(w) for f in files for w in f.words}
    rest = [w for w in ours if not any(w in f.words for f in files) and bare(w) not in heard]
    if not rest:
        return "spelling", ""
    scanned = {w for f in files if f.scan for w in f.words if w not in known}
    if all(any(abs(len(s) - len(w)) < 3 and (w in s or distance(w, s) <= max(1, len(w) // 4)) for s in scanned)
           for w in rest):
        return "scan", ""
    return "not_found", ""


def compare(text: Text, files: list[File], known: set[str]) -> list[tuple[str, str, str]]:
    """Every departure of one clause: (class, the clause around it, the official words)."""
    words, n, out = text.words, len(text.words), []
    if n < 3:
        if n and not any(f.has(words) for f in files):
            out.append((_classify(words, 0, n, files, known), 0, n))
    else:
        found = [False] * n
        for i, triple in enumerate(zip(words, words[1:], words[2:])):
            if any(triple in f.triples for f in files):
                found[i] = found[i + 1] = found[i + 2] = True
        i = 0
        while i < n:
            j = i
            while j < n and not found[j]:
                j += 1
            if j > i:
                out.append((_classify(words, i, j, files, known), i, j))
            i = j + 1
        for i in range(2, n - 1):  # a word more in the official text
            pair = (words[i - 1], words[i])
            if not (found[i - 1] and found[i]) or any(pair in p for f in files for p in f.pairs):
                continue
            extra = []
            for f, theirs, order, at in _between(words, i, i, files):
                whole = {order.line[k] for k in range(at, at + len(theirs))}
                margin = all(order.line.count(x) == sum(order.line[k] == x for k in range(at, at + len(theirs)))
                             for x in whole)
                extra.append(None if margin or any(w not in known or w == "יבוא" for w in theirs) else " ".join(theirs))
            if extra and all(extra):
                out.append((("missing", extra[0]), i, i))
    result = [(kind, " ".join([*words[max(0, i - 3):i], "[" + " ".join(words[i:j]) + "]", *words[j:j + 3]]), theirs)
              for (kind, theirs), i, j in out if kind != "same"]
    for i in range(1, n):
        ours = [x for x in text.numbers[i] if x.isdigit()]
        if not ours:
            continue
        # Two words are not enough to know the place: "section or section".
        options = [order.numbers[k + 1] for f in files for order, pairs in zip(f.orders, f.pairs)
                   for k in pairs.get((words[i - 1], words[i]), ())
                   if (i > 1 and order.words[k - 1] == words[i - 2])
                   or (i + 1 < n and order.words[k + 2:k + 3] == [words[i + 1]])]
        options = [[x for x in o if x.isdigit()] for o in options]
        # A footnote's number may stick to a year: 21958.
        if any(options) and not any(all(any(x == y or (len(x) == 4 and y.endswith(x)) or x in y for y in o)
                                        for x in ours) for o in options):
            result.append(("number", " ".join([*words[max(0, i - 3):i], "[" + " ".join(ours) + "]", *words[i:i + 3]]),
                           " / ".join(sorted({" ".join(o) for o in options if o})[:4])))
    return result


def own_words(runs) -> str:
    """The legislator's words: without the editor's notes and what is struck out."""
    return "".join(r.text + own_words(r.runs) for r in runs if r.kind not in ("note", "struck"))


def clauses(nodes, section="", amended=""):
    for node in nodes:
        number = node.number or "" if node.kind == "section" else section
        by = node.amended_by or amended
        for runs in [node.runs, *(cell for row in node.rows for cell in row)]:
            if text := own_words(runs).strip():
                yield number, by, text
        yield from clauses(node.children, number, by)


_ours: set[str] = set()   # every word on the site
_known: set[str] = set()  # those that three laws or more have


def check(law_id: str) -> dict:
    law = law_model.load(official.DATA_DIR / f"{law_id}.json")
    history = [a for a in law.history if not a.struck]
    urls = list(dict.fromkeys(a.url for a in history if official.is_official(a.url)))
    files = [File(url, [read(order, _ours) for order in orders]) for url in urls if (orders := official.lines(url))]
    out = {"id": law_id, "title": law.title, "publications": len(history), "files": len(files),
           "without_file": len(history) - sum(a.url in {f.url for f in files} for a in history),
           "words": 0, "classes": Counter(), "findings": []}
    if not files:
        return out
    for section, amended, clause in clauses(law.preamble + law.body):
        text = read([clause])
        out["words"] += len(text.words)
        for kind, ours, theirs in compare(text, files, _known):
            if kind == "not_found" and out["without_file"]:
                kind = "no_file"
            elif amended and kind in ("missing", "number"):
                kind = "amended"
            out["classes"][kind] += 1
            finding = {"section": section, "amended": amended, "class": kind, "ours": ours, "official": theirs}
            if kind in FINDINGS and finding not in out["findings"]:
                out["findings"].append(finding)
    return out


def _start() -> None:
    seen: Counter = Counter()
    for path in official.DATA_DIR.glob("*.json"):
        law = law_model.load(path)
        seen.update({w for *_, clause in clauses(law.preamble + law.body) for w in read([clause]).words})
    _ours.update(seen)
    _known.update(w for w, n in seen.items() if n > 2)


def publish(results: list[dict]) -> None:
    """The result of each law for its page: how much could be compared, and the places to look at."""
    laws = {r["id"]: {
        "publications": r["publications"], "without_file": r["without_file"], "files": r["files"],
        "findings": [{k: f[k] for k in ("section", "ours", "official")} | ({"number": True} if f["class"] == "number" else {})
                     for f in r["findings"]],
    } for r in results}
    PUBLISHED.parent.mkdir(parents=True, exist_ok=True)
    lines = ",\n".join(f"{json.dumps(i)}: {json.dumps(law, ensure_ascii=False)}" for i, law in laws.items())
    PUBLISHED.write_text("{\n" + lines + "\n}\n", encoding="utf-8")


def main() -> int:
    ids = [a for a in sys.argv[1:] if a.isdigit()] or sorted(p.stem for p in official.DATA_DIR.glob("*.json"))
    with ProcessPoolExecutor(initializer=_start) as pool:
        big_first = sorted(ids, key=lambda i: -(official.DATA_DIR / f"{i}.json").stat().st_size)
        results = sorted(pool.map(check, big_first), key=lambda r: r["id"])
    REPORT.write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")
    if len(sys.argv) == 1:
        publish(results)
    classes = sum((Counter(r["classes"]) for r in results), Counter())
    print(f"{len(results)} laws, {sum(r['words'] for r in results)} words", dict(classes))
    print(f"{sum(not r['without_file'] for r in results)} laws have every publication,"
          f" {sum(not r['without_file'] and not r['findings'] for r in results)} of them without a finding")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
