#!/usr/bin/env python3
"""Looks for amendments that the text of a law left out. It reports and changes nothing.

  python pipeline/israel/amendments.py            the places that nobody has read yet
  python pipeline/israel/amendments.py --all      also those that were read
  python pipeline/israel/amendments.py --accept   marks what is found now as read

An amendment says "in section 5, instead of X put Y". Y should stand in the law, unless a later amendment took it out.
The check reads every file of an amendment that was published digitally (from the 16th Knesset on), takes the words it
puts in and the words it takes out, and looks for them in the law. What it reports:

  inserted    the new words are not in the law, and no later amendment touched the section
  old words   a later amendment touched the section, but the words that were to go still stand there
  short       the same, for one or two words
  deleted     words or a section that were to go still stand there

Most of the places are no fault: a temporary provision, an amendment that was itself changed before it took effect, a
clause that belongs to another law of the same file. Read the clause and the law, and only then write a correction in
data/corrections/israel.json. Older files are scans, and are not read here.
"""
from __future__ import annotations

import argparse
import json
import logging
import re
import sys
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from common import law_model  # noqa: E402
from israel import crosscheck, digital, official  # noqa: E402
from israel.knesset import hebrew_year  # noqa: E402
from israel.web import USER_AGENT  # noqa: E402

ROOT = official.laws.ROOT
CACHE = ROOT / "data" / "raw" / "israel" / "amendments"
READ = ROOT / "data" / "crosscheck" / "israel-amendments.json"
FIRST_DIGITAL = (16, 299900)

NUMBER = r"(\d+[א-ת]{0,3}\d{0,2}(?:\([^)]{1,4}\)\d?)*)"
YEAR = re.compile(r"ה?תש[א-ת]*[\"״']?[א-ת]?")
LEAD = re.compile(r"^\W*(?:\([^)]{1,4}\)\s*)*(?:ב|אחרי |במקום |לפני )?סעיף " + NUMBER
                  + r"(?!\s*(?:לחוק|לפקודת|בחוק|לפקודה|לתקנות)(?! העיקרי| האמור))")
INSIDE = re.compile(r"(?:ב|אחרי |במקום |לפני )סעיף " + NUMBER
                    + r"(?=\s*(?:,|–|-|לחוק העיקרי|לפקודה,|בטל|יבוא|בחוק העיקרי|לפקודה –))")
SIDE_TITLE = re.compile(r"(?:תיקון|הוספת|החלפת|ביטול) סעי(?:ף|פים) " + NUMBER)
NAMED = re.compile(r"(?:^|[ב\s])((?:חוק|פקודת|פקודה|חוק-יסוד|חוק־יסוד)[^,<:;\"]{2,120}?)(?: \[[^\]]*\])?,? "
                   r"(?:ה?תש[א-ת]{0,3}[\"״][א-ת]|19\d\d)")
OTHER = re.compile(r"^\W*(?:\(\S{1,4}\)\s*)*(?:ב|על אף האמור ב)"
                   r"((?:חוק|פקודת|חוק-יסוד|חוק־יסוד|תקנות|צו) (?!העיקרי|זה)[^,;:\"<–]{2,110})")
PUT = re.compile(r"(?:ייבוא|יבואו|יבוא|ייווסף|יוסף)\s*[-–:]?\s*")
OPEN = re.compile(r"(?<![א-ת0-9])[\"”“'´]{1,2}")
CLOSE = re.compile(r"[\"”](?=\s*(?:[;.,)]|$|ו?במקום|ו?אחרי|ובסופ|בסופ|ו?המיל|ובכל|–|-))")
INSTEAD = re.compile(r"(?:במקום|אחרי|לפני) (?:המיל(?:ה|ים) )?[\"”]([^\"”]{2,120})[\"”]")
OUT = re.compile(r"(?:המיל(?:ה|ים)|הסיפה החל במיל(?:ה|ים)|ההגדרה|הקטע החל במיל(?:ה|ים)) [\"”]([^\"”]{4,200})[\"”]"
                 r"[^;.]{0,60}?(?:–|-)? ?(?:יימחק|תימחק|ימחק)")
SECTION_OUT = re.compile(r"סעיפ?י?[םף]? (\d+[א-ת]{0,3}\d{0,2}) ?(?:לחוק העיקרי|לפקודה)? ?[–-] ?(?:בטל|יימחק)")
TEMPORARY = re.compile("יקראו|ייקרא|כאילו")


def norm(text: str) -> str:
    return re.sub(r"[\s\-–־­,]+", " ", text).replace('"', "").strip()


def stands(what: str, text: str) -> bool:
    return bool(re.search("(?<![א-ת])" + re.escape(norm(what)) + "(?![א-ת])", text))


def words(text: str) -> list[str]:
    return [crosscheck.bare(w) if len(w) > 2 else w for w in crosscheck.read([text]).words]


def threes(w: list[str]) -> list[tuple]:
    return list(zip(w, w[1:], w[2:]))


# ---------------------------------------------------------------- the laws

def _runs(runs) -> str:
    return "".join(r.text + _runs(r.runs) for r in runs)


def _text(nodes) -> str:
    out = []
    for n in nodes:
        title = n.title if isinstance(n.title, str) else _runs(n.title) if n.title else ""
        out += [title or "", _runs(n.runs), *(_runs(c) for row in n.rows for c in row), _text(n.children)]
    return " ".join(filter(None, out))


def _years(node) -> set[int]:
    return {hebrew_year(y) or 0 for y in YEAR.findall(node.amended_by or "")}.union(*map(_years, node.children))


def _sections(nodes, out: dict) -> dict:
    for n in nodes:
        if n.kind == "section":
            s = out.setdefault(re.sub(r"[ .]", "", n.number or ""), {"years": set(), "text": ""})
            s["years"] |= _years(n)
            s["text"] += " " + _text([n])
        else:
            _sections(n.children, out)
    return out


def load(law_id: str) -> tuple[str, dict]:
    law = law_model.load(official.DATA_DIR / f"{law_id}.json")
    body = law.preamble + law.body
    sections = _sections(body, {})
    for s in sections.values():
        s["start"], s["text"] = s["text"].strip()[:60], norm(s["text"])
    name = re.split(r",? ?ה?תש", re.sub(r"\[.*?\]|\(.*?\)", "", law.title))[0]
    return law_id, {"title": law.title, "name": norm(name), "threes": set(threes(words(_text(body)))),
                    "sections": sections,
                    "history": [(a.citation, a.url, hebrew_year(a.citation) or 0) for a in law.history if not a.struck]}


# ---------------------------------------------------------------- the files

def is_digital(url: str | None) -> bool:
    if not url or not url.startswith("https://fs.knesset.gov.il/"):
        return False
    n = re.findall(r"\d+", url)
    return (int(n[0]), int(n[-1])) >= FIRST_DIGITAL


def _parsed(url: str) -> Path:
    return CACHE / (url.rsplit("/", 1)[-1] + ".json")


def fetch(url: str) -> str | None:
    """Keeps the paragraphs of a file. Returns what went wrong."""
    import urllib.request
    if _parsed(url).exists():
        return None
    logging.disable(logging.ERROR)
    pdf = CACHE / url.rsplit("/", 1)[-1]
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": USER_AGENT}), timeout=60) as r:
            pdf.write_bytes(r.read())
        keep = ("page", "text", "section", "title", "centred")
        blocks = [{k: b[k] for k in keep} for b in digital.paragraphs(digital.pages(str(pdf)))]
        _parsed(url).write_text(json.dumps(blocks, ensure_ascii=False), encoding="utf-8")
    except Exception as e:  # one bad file must not stop the others
        return f"{url} {e!r}"[:200]
    finally:
        pdf.unlink(missing_ok=True)
    return None


def changes(blocks: list[dict], names: dict[str, str]) -> list[dict]:
    """What a file puts in and takes out: [{law, section, page, before, new | old | whole}]. names: law id -> name."""
    order = sorted(((n, i) for i, n in names.items() if n), key=lambda x: -len(x[0]))

    def find(name: str) -> str | None:
        name = norm(name)
        return next((i for n, i in order if name.startswith(n) or n.startswith(name) and len(name) > 12), None)

    out: list[dict] = []
    main = law = None
    section, pending = "", None

    def add(page, before, **what):
        out.append({"law": law, "section": section, "page": page, "before": before, **what})

    def flush():
        nonlocal pending
        if pending:
            add(pending["page"], pending["before"], new=" ".join(pending["text"]))
        pending = None

    for b in blocks:
        t = b["text"]
        if pending:
            pending["text"].append((b["section"] + ". " if b["section"] else "") + t)
            if re.search(r"[\"”]\s*[;.,]?\s*$", t) or len(pending["text"]) > 60:
                flush()
            continue
        if b["centred"] and re.search("ה?תש", t):  # the name of the amending law
            main = law = find(re.sub("^חוק לתיקון ", "", t))
            continue
        named, other = NAMED.search(t[:200]), OTHER.match(t)
        if named and named.start() < 30 and (b["section"] or re.match(r"\W*(?:\(\S{1,4}\)\s*)*ב?(?:חוק|פקוד)", t)):
            law, section = find(named[1]), ""
        elif other:
            law, section = find(other[1]), ""
        elif main and re.search("לחוק העיקרי|בחוק העיקרי|לפקודה", t[:80]):
            law = main
        side = SIDE_TITLE.search(b["title"] or "") if b["section"] else None
        at = LEAD.match(t) or INSIDE.search(t[:120]) or side
        if at:
            section = at[1].split("(")[0]
        elif b["section"] and not re.search(r"סעיף \d", t[:120]):
            section = ""
        if law is None:
            continue
        for m in OUT.finditer(t):
            add(b["page"], m[0][:300], old=m[1])
        for m in SECTION_OUT.finditer(t):
            out.append({"law": law, "section": m[1], "page": b["page"], "before": t[:200], "whole": True})
        for m in PUT.finditer(t):
            rest, before = t[m.end():], t[max(0, m.start() - 160):m.end()]
            if not rest.strip():  # the text begins in the next paragraph
                pending = {"page": b["page"], "before": before, "text": []}
                break
            opened = OPEN.match(rest)
            if not opened:
                continue
            rest = rest[opened.end():]
            closed = CLOSE.search(rest)
            if not closed:
                pending = {"page": b["page"], "before": before, "text": [rest]}
                break
            add(b["page"], before, new=rest[:closed.start()])
    flush()
    return out


def _changes(item) -> list[dict]:
    url, ids = item
    if not _parsed(url).exists():
        return []
    blocks = json.loads(_parsed(url).read_text(encoding="utf-8"))
    return [{**c, "url": url} for c in changes(blocks, {i: LAWS[i]["name"] for i in ids})]


# ---------------------------------------------------------------- the comparison

def judge(c: dict, law: dict, later: bool, elsewhere) -> str | None:
    """The kind of the finding, or None. later: a newer amendment touched the section."""
    s = law["sections"].get(c["section"])
    if "new" not in c:
        if not s or later:
            return None
        if c.get("whole"):
            return "deleted" if len(s["text"]) > 40 and not re.search("בוטל|פקע|בטל", s["start"]) else None
        return "deleted" if stands(c["old"], s["text"]) else None
    if TEMPORARY.search(c["before"]):
        return None
    old = INSTEAD.findall(c["before"])
    w = words(c["new"])
    if len(w) < 3:
        if old and s and not later and stands(old[-1], s["text"]) and norm(c["new"]) not in s["text"] \
                and norm(c["new"]) not in norm(old[-1]):
            return "short"
        return None
    t = threes(w)
    found = sum(x in law["threes"] for x in t) / len(t)
    if found >= .6 or elsewhere(t):
        return None
    if later:
        return "old words" if old and s and stands(old[-1], s["text"]) else None
    added = re.match(r"\W*(\d+[א-ת]{1,3}\d{0,2})\s*\.", c["new"])
    if found >= .42 or not (s or added) or s and re.match(r"\W*(פוקע|\(?בוטל|\(?פקע)", s["start"]):
        return None
    return "inserted" if not old or not s or stands(old[-1], s["text"]) else None


def key(c: dict) -> str:
    return "|".join([c["law"], c["url"].rsplit("/", 1)[-1], c["section"], norm(c.get("new") or c.get("old") or "")[:40]])


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--all", action="store_true")
    parser.add_argument("--accept", action="store_true")
    parser.add_argument("--offline", action="store_true", help="only the files that were downloaded before")
    args = parser.parse_args()
    global LAWS
    CACHE.mkdir(parents=True, exist_ok=True)
    with ProcessPoolExecutor() as pool:
        LAWS = dict(pool.map(load, [p.stem for p in official.DATA_DIR.glob("*.json")], chunksize=20))
        files: dict[str, list[str]] = defaultdict(list)
        for i, law in LAWS.items():
            for _, url, _ in law["history"][1:]:
                if is_digital(url) and i not in files[url]:
                    files[url].append(i)
        failed = [] if args.offline else [e for e in pool.map(fetch, files, chunksize=4) if e]
    with ProcessPoolExecutor(mp_context=get_context("fork")) as pool:
        found = [c for part in pool.map(_changes, files.items(), chunksize=20) for c in part]

    anywhere = {hash(x) for law in LAWS.values() for x in law["threes"]}
    order = {(i, url): n for i, law in LAWS.items() for n, (_, url, _) in reversed(list(enumerate(law["history"]))) if n}
    touched = defaultdict(set)
    for c in found:
        touched[c["law"], c["section"]].add(order[c["law"], c["url"]])
    findings = []
    for c in found:
        law = LAWS[c["law"]]
        n = order[c["law"], c["url"]]
        c["citation"], _, year = law["history"][n]
        s = law["sections"].get(c["section"])
        later = any(k > n for k in touched[c["law"], c["section"]]) or bool(s) and any(y > year for y in s["years"])
        c["kind"] = judge(c, law, later, lambda t: sum(hash(x) in anywhere for x in t) / len(t) >= .6)
        if c["kind"]:
            findings.append(c)

    read = json.loads(READ.read_text(encoding="utf-8")) if READ.exists() else {"read": []}
    seen = set(read["read"])
    new = [c for c in findings if args.all or key(c) not in seen]
    for c in sorted(new, key=lambda c: (c["law"], c["url"], c["page"])):
        print(f"{c['kind']:9} {c['law']} {LAWS[c['law']]['title'][:45]} § {c['section']} | {c['citation']} "
              f"{c['url']}#page={c['page']}\n    {c['before'][-130:]} >> {(c.get('new') or c.get('old') or '')[:160]}")
    print(f"{len(files)} files, {len(found)} changes, {len(findings)} findings {dict(Counter(c['kind'] for c in findings))}, "
          f"{len(new)} shown", *failed, sep="\n")
    if args.accept:
        READ.write_text(json.dumps({"files": len(files), "changes": len(found), "read": sorted(seen | set(map(key, findings)))},
                                   ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
