"""From which day does an amendment hold? Reads the official booklets and writes data/history/effect.json:

{url: {law id: {"day": the day for the whole law, "sections": {section: day}, "unclear": [clauses that a person has to read]}}}

An amendment holds from the day it was published, unless it says something else ("תחילתו של חוק זה ..."). Only clauses of a known
form are read here; a clause of any other form goes to "unclear", and what a person read in the booklet stands in
data/history/effect-hand.json, in the same form, and wins."""
from __future__ import annotations

import datetime as dt
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from israel import amendments as am  # noqa: E402
from israel import convert  # noqa: E402
from israel import openlaw_parser as openlaw  # noqa: E402
from israel.history import RAW  # noqa: E402
from israel.knesset import hebrew_year  # noqa: E402

DATA = Path(__file__).resolve().parents[2] / "data" / "history"
MONTHS = {m: n for n, group in enumerate(("ינואר", "פברואר", "מרס מרץ מארס", "אפריל", "מאי", "יוני", "יולי", "אוגוסט", "ספטמבר", "אוקטובר",
                                          "נובמבר", "דצמבר"), 1) for m in group.split()}
DATE = re.compile(rf"(\d{{1,2}})\s*ב?({'|'.join(MONTHS)})\s*,?\s*(\d{{4}})")
NUMBERS = {"יום": 1, "חודש": 1, "שנה": 1, "חודשיים": 2, "שנתיים": 2, "שבועיים": 2, "שלושה": 3, "שלוש": 3, "ארבעה": 4, "ארבע": 4, "חמישה": 5,
           "חמש": 5, "שישה": 6, "ששה": 6, "שש": 6, "שבעה": 7, "שבע": 7, "שמונה": 8, "תשעה": 9, "עשרה": 10, "שלושים": 30, "ארבעים וחמישה": 45,
           "ארבעים": 40, "שישים": 60, "ששים": 60, "תשעים": 90, "שנים עשר": 12, "שניים עשר": 12, "שמונה עשר": 18, "ארבעה עשר": 14, "ארבעה-עשר": 14}
_UNIT = r"(ימים|יום|חודשיים|חודשים|חודש|שנתיים|שנים|שנה|שבועות|שבועיים)"
_PUBLISHED = r"(?:ש?מ?ל?יום |ש?מ?מועד |מ)(?:ה?פרסומו|ה?פרסומם|פרסום)(?: של (?:חוק|תיקון) זה| ברשומות| חוק זה|)"
PERIOD = re.compile(rf"(?:(\d+|{'|'.join(sorted(NUMBERS, key=len, reverse=True))}) )?{_UNIT} {_PUBLISHED}")
FIRST = re.compile(r"ב[-–־ ]*1 (?:בחודש|לחודש|בחודש הראשון) ש(?:ל)?אחר(?:י)?\s*")
_END = re.compile(r"[;,]? (?:ואולם|אולם|תקנות ראשונות|והוראותי|והוא |והם |והיא |על אף|לעניין זה|וה?חל מ).*$", re.S)  # what follows doesn't move the day
SETS = re.compile(r"^\W*(?:\(\S{1,4}\) ?)*(?:על אף (?:האמור|הוראות)[^,]*, ?)?תחילת[וםןה]\b")
SUBJECT_ALL = re.compile(r"תחילת[וה] של (?:חוק(?:[-־]יסוד)?|תיקון|פקודה) זה")
NUM = r"\d+[א-ת]{0,3}\d{0,2}[א-ת]?"
SIGNED = re.compile(r"\s(?:[א-ת'\"\-]+ ){1,4}ראש הממשלה\b.*$|\s*<sup>.*$|\s+(?:בנימין נתניהו|אהוד אולמרט|נפתלי בנט|יאיר לפיד|אריאל שרון)\b.*$", re.S)


_LETTERS = "אבגדהוזחטיכלמנסעפצקרשת"
_ORDER = [t + u for t in ("", "י", "כ", "ל", "מ", "נ", "ס") for u in ("", *"אבגדהוזחט") if t + u]
_ORDER[14:16] = ["טו", "טז"]


def plus(day: str, n: int, unit: str) -> str:
    d = dt.date.fromisoformat(day)
    if unit.startswith("שבוע"):
        return (d + dt.timedelta(7 * n)).isoformat()
    if unit in ("ימים", "יום"):
        return (d + dt.timedelta(n)).isoformat()
    months = d.month - 1 + n * (12 if unit.startswith("שנ") else 1)
    y, m = d.year + months // 12, months % 12 + 1
    last = (dt.date(y + m // 12, m % 12 + 1, 1) - dt.timedelta(1)).day
    return dt.date(y, m, min(d.day, last)).isoformat()


def first_of_next(day: str) -> str:
    return plus(day[:8] + "01", 1, "חודשים")


def day_of(clause: str, published: str, start: str | None = None) -> str | None:
    """The day that the words after "תחילתו של ..." name, if they are of a form that leaves no doubt."""
    c = re.sub(r"\([^()]*(?:להלן|בסעיף זה|בפרק זה|בחוק זה)[^()]*\)", "", clause)
    c = re.split(r",? (?:והוא|והם|והיא|והוראותי|ו?יחול)", c)[0]
    if start and (m := re.search(rf"(?:(\d+|{'|'.join(sorted(NUMBERS, key=len, reverse=True))}) )?{_UNIT} מיום התחילה", c)):
        if not DATE.search(c):
            unit, word = m[2], m[1] or ""
            n = 2 if unit in ("חודשיים", "שנתיים", "שבועיים") and not word else int(word) if word.isdigit() else NUMBERS.get(word, 1)
            return plus(start, n, unit)
    if start and re.search(r"ביום תחילתו של חוק זה|ביום התחילה$", c.strip(" .;")):
        return start
    if re.search(r"לפי המאוחר|לפי המוקדם|שיקבע|תקנות|בצו|ואולם|אולם|ובלבד|יום התחילה|כניסת|התקיימו|שנת הלימודים|תחילתו של (?:חוק|תיקון|סעיף|פרק)(?! זה)|ולא יאוחר", c):
        return None
    dates = {f"{int(y):04}-{MONTHS[m]:02}-{int(d):02}" for d, m, y in DATE.findall(c)}
    if len(dates) > 1:
        return None
    period = PERIOD.search(c)
    first = FIRST.search(c)
    if dates:
        return None if period or first else dates.pop()
    if period:
        unit = period[2]
        n = 2 if unit in ("חודשיים", "שנתיים", "שבועיים") and not period[1] else int(period[1]) if (period[1] or "").isdigit() else NUMBERS.get(period[1] or "", 1)
        end = plus(published, n, unit)
        if first:
            return first_of_next(end) if first.start() < period.start() else None
        return end
    if first and re.search(r"פרסומו|פרסום", c[first.start():]):
        return first_of_next(published)
    if re.search(r"ב?(?:יום|מועד) (?:ה)?פרסומו|ביום פרסום חוק זה|ביום פרסומם|עם פרסומו", c) and not re.search(r"\d", c.split("פרסומ")[0][-12:]):
        return published
    return None


def sections_of(text: str) -> list[str]:
    """'סעיפים 6 עד 6ה ו-12(א)' -> [6, 6ה, ...]; None when a range can't be spelled out."""
    out = []
    text = re.sub(r"\([^()]*\)\d?", "", text)
    for m in re.finditer(rf"({NUM})(?:\s+עד\s+({NUM}))?", text):
        out.append(m[1])
        if m[2]:
            a, b = (re.match(rf"(\d+)([{_LETTERS}]*)(\d*)$", x) for x in (m[1], m[2]))
            if not a or not b:
                return []
            if m[1].isdigit() and m[2].isdigit():
                out += [str(n) for n in range(int(m[1]) + 1, int(m[2]) + 1)]
            elif a[1] == b[1] and not a[3] and not b[3] and b[2] in _ORDER:
                first = _ORDER.index(a[2]) + 1 if a[2] in _ORDER else 0
                out += [a[1] + x for x in _ORDER[first:_ORDER.index(b[2]) + 1]]
            else:
                return []
    return out


def read(blocks: list[dict], names: dict[str, str], published: str) -> dict[str, dict]:
    """law id -> its record. names: law id -> name, for the laws that this file amends."""
    order = sorted(((n, i) for i, n in names.items() if n), key=lambda x: -len(x[0]))

    def find(name: str) -> str | None:
        name = am.norm(name)
        return next((i for n, i in order if name.startswith(n) or n.startswith(name) and len(name) > 12), None)

    out = {i: {"day": published, "sections": {}, "unclear": []} for i in names}
    own = defaultdict(lambda: defaultdict(set))  # section of the amending law -> law -> sections it changes
    main = law = None
    at_section = ""
    clauses = []
    chapter, chapters = 0, defaultdict(set)
    quoted = False
    for b in blocks:
        t = b["text"]
        if quoted:
            quoted = not re.search(r"[\"”]\s*[;.,]?\s*$", t)
            continue
        if b["centred"] and re.search("ה?תש", t) and not re.match("(?:פרק|סימן)", t):
            main = law = find(re.sub("^חוק לתיקון ", "", t))
        if re.match(r"פרק [א-ת]", t) and len(t) < 160:
            chapter += 1
        if b["section"]:
            at_section = b["section"]
        named, other = am.NAMED.search(t[:200]), am.OTHER.match(t)
        sets = SETS.match(t)
        if not sets:
            if named and named.start() < 30 and (b["section"] or re.match(r"\W*(?:\(\S{1,4}\)\s*)*ב?(?:חוק|פקוד)", t)):
                law = find(named[1])
            elif other:
                law = find(other[1])
            elif main and re.search("לחוק העיקרי|בחוק העיקרי|לפקודה", t[:80]):
                law = main
            if law:
                chapters[chapter].add(law)
                at = am.LEAD.match(t) or am.INSIDE.search(t[:120]) or (am.SIDE_TITLE.search(b["title"] or "") if b["section"] else None)
                if at:
                    own[at_section][law].add(at[1].split("(")[0])
                else:
                    own[at_section][law]
            if am.PUT.search(t) and re.search(r"[\"”]", t[am.PUT.search(t).end():][:3]) and not re.search(r"[\"”]\s*[;.,]?\s*$", t) or re.search(r"(?:יבוא|יבואו):?\s*$", t):
                quoted = True
        else:
            clauses.append((SIGNED.sub("", t), law, main, chapter, at_section))

    multi = len(names) > 1
    excepted = []

    def this(rest: str):
        return re.match(r"(?:פרק|סימן) זה", rest)
    for text, law, main, chapter, section in clauses:
        m = re.match(rf"^\W*(?:\(\S{{1,4}}\) ?)*(?:על אף (?:האמור|הוראות)[^,]*, ?)?תחילת[וםןה] (?:של )?(.*)$", text, re.S)
        rest = m[1] if m else text
        whole = SUBJECT_ALL.match(text[re.match(r"^\W*?(?:\(\S{1,4}\) ?)*(?=\w)", text).end():])
        # "of this law, except sections 3 and 5": those have a clause of their own, or nobody knows
        rest = _END.sub("", rest)
        but = re.search(r",? למעט (.*?)(?:,|\s)(?= ?(?:ביום|ב[-–־]? ?1 |ב[-–]|\d+ (?:ימים|חודשים)|" + "|".join(NUMBERS) + "))", rest) if whole or this(rest) else None
        if but:
            rest = rest[:but.start()] + " " + rest[but.end():]
        this_chapter = this(rest)
        reach = set(names) if whole else (chapters[chapter] or set(names)) if this_chapter else {law or main} - {None} or set(names)
        begun = {out[i]["day"] for i in reach} if not whole else set()
        day = day_of(rest, published, begun.pop() if len(begun) == 1 else None)
        if whole or this_chapter:
            for i in reach:
                if day and "למעט" not in rest:
                    out[i]["day"] = day
                    if but:
                        excepted.append((i, but[1], main, text))
                else:
                    out[i]["unclear"].append(text)
            continue
        # "סעיפים 4א ו-4ה לחוק העיקרי, כנוסחם ..." names sections of the law; "סעיף 3" a section of the amending law
        s = re.match(rf"סעי(?:ף|פים) ((?:קטן |קטנים )?.*?)(?= (?:לחוק|לפקודה|לפקודת|לתקנות)|,? (?:כנוסח|ביום|ב[-–]|הוא|היא|שלושים|\d+ (?:ימים|חודשים)|{'|'.join(NUMBERS)}))", rest)
        numbers = sections_of(s[1]) if s and "קטן" not in s[1] else []
        if day and numbers and "למעט" not in rest:
            tail = rest[s.end():]
            if re.match(r"\s*(?:לחוק|לפקוד)", tail):
                said = am.norm(re.sub(r"\([^()]*\)", "", tail[:200])).strip()
                known = next((i for n, i in order if said.startswith("ל" + n)), None)
                generic = re.match(r"\s*(?:לחוק העיקרי|לפקודה|לחוק ה\S+,)", tail)
                if not known and not generic and multi:
                    continue  # another law of the same file, which the site follows by its own record or doesn't have
                target = known or (law or main if generic else None) or (next(iter(names)) if not multi else None)
                if target:
                    for n in numbers:
                        out[target]["sections"][n] = day
                    continue
            elif not re.match(r"\s*לתקנות", tail) and all(n in own for n in numbers):
                for n in numbers:
                    for i, changed in own[n].items():
                        if changed:
                            for c in changed:
                                out[i]["sections"][c] = day
                        elif len(own) and len({k for k in own if i in own[k]}) == 1:
                            out[i]["day"] = day
                        else:
                            out[i]["unclear"].append(text)
                continue
        for i in reach:
            out[i]["unclear"].append(text)
    for i, which, _, text in excepted:
        _excepted(out, own, i, which, text, multi)
    return out


def _excepted(out: dict, own: dict, i: str, which: str, text: str, multi: bool) -> None:
    """Sections that a clause leaves out must have got their day from another clause."""
    numbers = sections_of(which)
    if re.search("לחוק העיקרי|לפקוד", which):
        left = set(numbers)
    elif numbers and all(n in own for n in numbers) and "קטן" not in which and "פרק" not in which:
        left = {c for n in numbers for c in own[n].get(i, ())}
        if any(i in own[n] and not own[n][i] for n in numbers):
            left = {"?"}
    else:
        left = {"?"}
    if left - set(out[i]["sections"]):
        out[i]["unclear"].append(text)


def dates() -> dict[int, list[tuple[int, str]]]:
    """Hebrew year -> [(page of the book of laws, day it was published)]."""
    out = defaultdict(set)
    for path in convert.CACHE_DIR.glob("[0-9]*.json"):
        for r in json.loads(path.read_text(encoding="utf-8")).get("register") or []:
            if (y := hebrew_year(r["name"])) and r["page"] and r["date"]:
                out[y].add((int(r["page"]), r["date"]))
    return {y: sorted(v) for y, v in out.items()}


def published(year: int, page: int, book: dict) -> str | None:
    """The day of the booklet with this page: certain when the entries on both sides have the same day, or one is on the page."""
    exact = {d for p, d in book.get(year, []) if p == page}
    if len(exact) == 1:
        return exact.pop()
    below = [d for p, d in book.get(year, []) if p <= page]
    above = [d for p, d in book.get(year, []) if p >= page]
    return below[-1] if below and above and below[-1] == above[0] else None


def main() -> None:
    book = dates()
    use: dict[str, dict] = defaultdict(lambda: {"laws": {}, "at": set()})
    for path in sorted(convert.CACHE_DIR.glob("[0-9]*.json")):
        raw = json.loads(path.read_text(encoding="utf-8"))
        year = 0
        name = re.split(r",? ?ה?תש", re.sub(r"\[.*?\]|\(.*?\)", "", raw["page"]["title"]))[0]
        for a in openlaw.parse_history(openlaw.split_page(raw["page"]["content"]).history):
            year = hebrew_year(a.citation) or year
            pages = re.findall(r"(?<![\d-])(\d+)(?![\d-])", re.sub(r"תש\S*", "", a.citation))
            if year >= 5766 and pages and a.url and not a.citation.startswith('ק"ת'):
                use[a.url]["laws"][path.stem] = am.norm(name)
                use[a.url]["at"].add((year, int(pages[0])))
    out, count = {}, defaultdict(int)
    for url, u in use.items():
        days = {d for y, p in u["at"] if (d := published(y, p, book))}
        if len(days) != 1:
            count["no day of publication"] += 1
            out[url] = {"published": None, "at": sorted(u["at"]), "laws": {i: None for i in u["laws"]}}
            continue
        day = days.pop()
        if not am.is_digital(url) or not am._parsed(url).exists():
            count["no text"] += 1
            out[url] = {"published": day, "laws": {i: None for i in u["laws"]}}
            continue
        laws = read(json.loads(am._parsed(url).read_text(encoding="utf-8")), u["laws"], day)
        for r in laws.values():
            count["unclear" if r["unclear"] else "sections" if r["sections"] else "later" if r["day"] != day else "at once"] += 1
        out[url] = {"published": day, "laws": {i: {k: v for k, v in r.items() if v} for i, r in laws.items()}}
    (RAW / "effect.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(len(out), dict(count))


if __name__ == "__main__":
    main()
