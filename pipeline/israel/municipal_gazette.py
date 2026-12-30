#!/usr/bin/env python3
"""Bylaws whose file the ministry's list does not give: the text as published in קובץ התקנות, חיקוקי שלטון מקומי.

  python pipeline/israel/municipal_gazette.py          # after municipal.py, before missing.py

data/missing/municipal.json names the booklet of each bylaw: {ministry's number: {booklet, date, document}}. The PDF is
kept in data/raw/israel/gazette/. The text is read from the file letter by letter (`digital.py`); the schedules, which
are tables and forms, stay in the PDF, and the page links to the place where they begin.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from common.frontmatter import quote, render_frontmatter  # noqa: E402
from israel import digital, municipal  # noqa: E402
from israel.gazette import FILES  # noqa: E402

LIST = municipal.ROOT / "data" / "missing" / "municipal.json"
PDFS = municipal.ROOT / "data" / "raw" / "israel" / "gazette"
_NEXT = re.compile(r"(?:חוק עזר ל|הודעה|תיקון טעות|אימוץ)")
_DATE = re.compile(r'(?:[א-ל]{1,2}["\'״][א-ט]?|[א-ל][\'׳]) ב?[א-ת\' ]{2,12} ?(?:ב\' )?ה?תש[א-ת"״]{2,5} ?\(\d{1,2} ב[א-ת]+ \d{4}\)(?=.{0,12}\(?חמ |.{0,3}אני מאשר)')  # the day of signing, with the ministry's number of the file
_SCHEDULE = re.compile(r"^(?:ה?תוספת)(?: ?(?:ה?(?:ראשונה|שני[יה]{1,2}|שלישית|רביעית|חמישית))|$)")
_NOTE = re.compile(r'^<sup>[\d ]+</sup> ?(?:ס"ח|ק"ת|דיני|י"פ|נ"ח|ע"ר|פק"ת|חא"י|דמ"י|קת"ח)')
_FOOTNOTE_MARK = re.compile(r" ?<sup>[\d ,א-ד]+</sup>")
_STAMP = re.compile(r" ?(?:\d\d/\d\d/\d\d(?:\d\d)?|\d\d:\d\d|State of|Israel|Ministry|Justice|of|DoCenter)(?=\s|$)")
_SIGNED = re.compile(r"^- (?:" + _DATE.pattern.split("(?=.{0,12}")[0] + r"|אני מאשר)")
letters = lambda s: re.sub(r"[^א-ת]", "", s)  # noqa: E731


def pdf(entry: dict) -> Path:
    path = PDFS / f"4-{entry['booklet']}.pdf"
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["curl", "-fsS", "-m", "120", "-o", str(path), FILES + entry["document"]], check=True)
    return path


def split(text: str) -> list[str]:
    """A paragraph that took in the ones after it: a definition, or an item of the same list."""
    text = re.sub(r'(?<=;) (?="[^"]{2,60}"(?:, ?"[^"]{2,60}")*(?: ו?"[^"]{2,60}")? ?[–-])', "\n", text)
    return re.sub(r"(?<=[;.]) (?=\((?:\d{1,2}|[א-ת]{1,2}\d?)\) [א-ת\"])", "\n", text).split("\n")


def convert(job: tuple[str, dict]) -> tuple[str, str, str, int | None]:
    """(number, title, body, page of the first schedule)"""
    number, entry = job
    rows = digital.paragraphs(digital.pages(pdf(entry)))
    wanted = letters(re.split(r",? ?ה?תש", entry["name"])[0])
    start = next(i for i, r in enumerate(rows) if r["centred"] and r["page"] > 1 and wanted in letters(r["text"]))
    title = _FOOTNOTE_MARK.sub("", rows[start]["text"])
    out: list[str] = []
    schedule, depths = None, [0]
    for r in rows[start + 1:]:
        text = r["text"].strip()
        if r["centred"] and out and _NEXT.match(text):
            break
        if _SCHEDULE.match(text) and not r["section"]:
            schedule = r["page"]
            break
        if _NOTE.match(text) or not text:
            continue
        ended = _DATE.search(text)
        if ended:
            text = text[:ended.start()].strip()
        text = _FOOTNOTE_MARK.sub("", text)
        parts = [digital._MARK.sub(lambda m: f"{m[1]}**({m[2]})** ", part) for part in split(text)] if text else []
        if r["section"]:
            name = _STAMP.sub("", _FOOTNOTE_MARK.sub("", r["title"])).strip()
            out.append(f"\n### {r['section']}\\. {name}".rstrip() + f' <span id="section-{r["section"]}" />\n')
            depths = [100]
            out += [f"- {part}" for part in parts]
        elif r["centred"]:
            out.append(f"\n## {text}\n")
        elif parts:
            while len(depths) > 1 and depths[-1] > r["indent"] - 50:
                depths.pop()
            if r["indent"] > depths[-1] + 50 and out:
                depths.append(r["indent"])
            out += ["  " * (len(depths) - 1) + f"- {part}" for part in parts]
        if ended:
            break
    while (last := next((k for k in range(len(out) - 1, max(len(out) - 6, 0), -1) if _SIGNED.match(out[k].strip())), None)) is not None:
        del out[last:]
    body = re.sub(r"\n{3,}", "\n\n", "\n".join(out)).strip()
    for found, printed in entry.get("corrections", []):  # two layers of letters, one over the other
        assert found in body, (number, found)
        body = body.replace(found, printed)
    return number, title, body, schedule


def checked(body: str) -> list[str]:
    """What is wrong with the numbers of the sections, and characters that the file does not name."""
    numbers = [int(n) for n in re.findall(r"^### (\d+)", body, re.M)]
    gaps = [f"{a}→{b}" for a, b in zip([0, *numbers], numbers) if b not in (a, a + 1)]
    return gaps + ["unknown character"] * (digital.UNKNOWN in body) + ["no sections"] * (not numbers)


def page(old: str, title: str, body: str, entry: dict, schedule: int | None) -> str:
    field = lambda k: re.search(rf"^{k}: (.*)$", old, re.M)[1]  # noqa: E731
    url = FILES + entry["document"]
    front = [f"title: {quote(title)}", "hide_table_of_contents: true",
             *[f"{k}: {field(k)}" for k in ("authority", "authority_type", "district", "subject")],
             f"publication_date: {entry['date']}", *["temporary: true"] * ("הוראת שעה" in title),
             "text_version: as_enacted", *["changed_later: true"] * bool(entry.get("later")), f"description: {quote(f'{title}: הנוסח המקורי כפי שפורסם ברשומות, לקריאה חינם ב-Codex Civica.')}",
             f"source_name: {quote('משרד המשפטים, רשומות')}", f"source_url: {quote(url)}",
             f"source_revised_at: {quote(entry['date'])}", "generated_by: pipeline/israel/municipal_gazette.py"]
    day = ".".join(str(int(n)) for n in reversed(entry["date"].split("-")))
    body = re.sub(r"\(A\) ?(?:85 ?dB|dB ?85)=LAeq", "LAeq=85dB(A)", body)  # a formula, set from left to right
    text = f"# {title}\n\n{body}\n"
    if schedule:
        text += (f"\n## תוספות\n\n- התוספות לחוק העזר הן טבלאות או טפסים, והן מופיעות [בקובץ הרשמי, מעמוד {schedule} בקובץ]"
                 f"({url}#page={schedule}).\n")
    text += f"\n## מקורות רשמיים: הפרסום המקורי\n\n- [ק\"ת, חיקוקי שלטון מקומי {entry['booklet'].split('-')[0]} ({day})]({url})\n"
    if entry.get("later"):
        text += "\n## מקורות רשמיים: פרסומים מאוחרים יותר\n\n"
        for x in entry["later"]:
            day = ".".join(str(int(n)) for n in reversed(x["date"].split("-")))
            what = "חוק עזר חדש באותו שם" if x.get("new") else "תיקון"
            text += f"- [{what}: ק\"ת, חיקוקי שלטון מקומי {x['booklet'].split('-')[0]} ({day})]({FILES + x['document']})\n"
    return render_frontmatter(front) + text


def typed(number: str) -> str:
    """A text typed from an official page: data/missing/municipal-texts/<number>.md, a JSON head and the body.
    `undated`: the booklet is not the first publication."""
    _, head, body = (municipal.TEXTS / f"{number}.md").read_text(encoding="utf-8").split("---\n", 2)
    head = json.loads(head)
    row, authority = municipal.row_of(number)
    ministry = municipal.MINISTRY + row["מזהה נושא"]
    url, title, whole = head.get("file"), head["title"], head.get("as_enacted")
    front = [f"title: {quote(title)}", "hide_table_of_contents: true", f"authority: {quote(row['גוף מוניציפלי'])}",
             f"authority_type: {quote(authority['סוג גוף'])}", f"district: {quote(authority['מחוז'])}", f"subject: {quote(row['נושא'])}",
             *[f"publication_date: {head['date']}"] * ("undated" not in head), *["text_version: as_enacted"] * bool(whole), *["changed_later: true"] * ("later" in head),
             f"source_name: {quote('משרד המשפטים, רשומות' if url else 'משרד הפנים, מבט פנים לרשויות')}",
             f"source_url: {quote(url or ministry)}", f"source_revised_at: {quote(head['date'] if whole else row['תאריך עדכון'])}",
             "generated_by: pipeline/israel/municipal_gazette.py"]
    day = lambda d: ".".join(str(int(n)) for n in reversed(d.split("-")))  # noqa: E731
    text = f"# {title}\n\n{body.strip()}\n"
    if url:
        text += f"\n## מקורות רשמיים{': הפרסום המקורי' if 'undated' not in head else ''}\n\n- [{head['booklet']} ({day(head['date'])})]({url}#page={head['page']})\n"
    if "later" in head:
        text += "\n## מקורות רשמיים: פרסומים מאוחרים יותר\n\n"
        for x in head["later"]:
            text += f"- [תיקון: ק\"ת, חיקוקי שלטון מקומי {x['booklet'].split('-')[0]} ({day(x['booklet'].split('-', 1)[1])})]({x['file']})\n"
    return render_frontmatter(front) + text


def main() -> int:
    for path in sorted(municipal.TEXTS.glob("*.md")):
        (municipal.PAGES_DIR / path.name).write_text(typed(path.stem), encoding="utf-8")
    entries = json.loads(LIST.read_text(encoding="utf-8"))
    with ProcessPoolExecutor() as pool:
        for number, title, body, schedule in pool.map(convert, entries.items()):
            target = municipal.PAGES_DIR / f"{number}.md"
            wrong = [w for w in checked(body) if w not in entries[number].get("as_printed", [])]
            print("CHECK" if wrong else "ok   ", number, len(re.findall(r"^### ", body, re.M)), "sections", schedule, title[:70], *wrong)
            target.write_text(page(target.read_text(encoding="utf-8"), title, body, entries[number], schedule), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
