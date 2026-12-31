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
_PUBLISHED = r"(?:ש?מ?ל?יום |ש?מ?מועד |מ)(?:ה?פרסומו|ה?פרסומם|ה?פרסום)(?: של (?:חוק|תיקון) זה| ברשומות| חוק זה|)"
PERIOD = re.compile(rf"(?:(\d+|{'|'.join(sorted(NUMBERS, key=len, reverse=True))}) )?{_UNIT} {_PUBLISHED}")
FIRST = re.compile(r"ב[-–־ ]*1 (?:בחודש|לחודש|בחודש הראשון) ש(?:ל)?אחר(?:י)?\s*")
_END = re.compile(r"[;,]? (?:ואולם|אולם|תקנות ראשונות|והוראותי|והוא |והם |והיא |על אף|לעניין זה|וה?חל מ).*$", re.S)  # what follows doesn't move the day
SETS = re.compile(r"^\W*(?:\(\S{1,4}\) ?)*(?:(?:על אף|בכפוף ל)(?:האמור|הוראות| האמור| הוראות| ?סעי)[^,]*, ?)?תחילת[וםןה]\b")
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


def day_unless(clause: str, published: str) -> str | None:
    """The day of a clause that also lets a minister put it off, or asks that regulations be ready by then."""
    m = re.search(r"[;,] ?(?:ו?רשאי|(?:ה?שר|ו?לשר|ה?שרים|שרת)\b[^;]{0,220}?רשאי|ובלבד ש|או במועד מאוחר|או מועד מאוחר|ואולם רשאי|ולא הותקנו)", clause)
    return day_of(clause[:m.start()], published) if m else None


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
            elif a[1] == b[1] and a[2] == b[2] and b[3].isdigit() and (a[3] or "0").isdigit():
                out += [a[1] + a[2] + str(n) for n in range(int(a[3] or 0) + 1, int(b[3]) + 1)]
            else:
                return []
    return out


def joined(text: str) -> str:
    """"סעיף 32 לה": the file puts a space inside some numbers."""
    return re.sub(r"(?<![\d.])(\d{1,3}) ((?!עד)[יכלמנסעפצ][א-ט]|ט[וז])(\d?)(?=[,(.;]| (?:לחוק|לפקוד|ו[־–-]|עד|ושל|כנוסח|ופרק|וסעי)|$)", r"\1\2\3", text)


def read(blocks: list[dict], names: dict[str, str], published: str) -> dict[str, dict]:
    """law id -> its record. names: law id -> name, for the laws that this file amends."""
    def bare(name: str) -> str:
        return re.sub("[יו]", "", name)  # ביטחון, בטחון
    order = sorted(((bare(n), i) for i, n in names.items() if n), key=lambda x: -len(x[0]))

    short = {}  # "חוק הטבות לניצולי שואה ... (בפרק זה – חוק ההטבות)"
    for b in blocks:
        for m in re.finditer(r"((?:חוק|פקודת) [^()]{4,120}?),? (?:\[נוסח [^\]]*\],? ?)?ה?תש[^()]{0,40}\((?:להלן|ב\S+ זה)[^()–-]{0,20}[–-] ?((?:חוק|פקודת) (?!העיקרי)[^()]{2,60})\)", b["text"]):
            short.setdefault(am.norm(m[2]).strip(), am.norm(m[1]))

    def find(name: str) -> str | None:
        name = am.norm(name).strip()
        name = next((short[k] for k in sorted(short, key=len, reverse=True) if name == k or name.startswith((k + " ", k + ","))), name)
        name = bare(name)
        return next((i for n, i in order if name.startswith(n) or n.startswith(name) and len(name) > 12), None)

    out = {i: {"day": published, "sections": {}, "unclear": []} for i in names}
    owns = defaultdict(lambda: defaultdict(lambda: defaultdict(set)))  # which law of the file -> section of the amending law -> law -> sections it changes
    main = law = None
    act, acts = 0, defaultdict(set)  # a booklet can hold several laws, each with sections from 1
    at_section = ""
    clauses = []
    chapter, chapters = 0, defaultdict(set)
    part, parts = 0, defaultdict(set)
    quoted = nested = False
    for at_block, b in enumerate(blocks):
        t = joined(b["text"])
        if b["centred"] and len(t) < 300 and not re.match(r"\W*(?:הצהרה|בקשה|הודעה|טופס|תוספת)", t) and (y := re.search(r"ה?תש\S*?[-–—־ ]+\d{4} ?(\*?)", t)):  # the title of a law; the asterisk leads to the day it passed
            if y[1] or next((x["section"] for x in blocks[at_block + 1:at_block + 4] if x["section"]), None) == "1":
                act += 1
                quoted = nested = False
        if b["section"]:
            nested = False
        elif n := re.match(r"\W*\d+[א-ת]?\d*\. ?((?:\(א\) ?)?\D.*)", t, re.S):  # "56. (א) תחילתו של חוק זה": a new law inside
            nested = len(names) > 1 and at_section.isdigit() and bool(SETS.match(n[1]))
        if nested:
            continue
        if quoted and b["section"] and b["section"].isdigit() and at_section.isdigit() and int(b["section"]) == int(at_section) + 1:
            quoted = False  # the next section of the booklet itself
        if quoted:
            quoted = not re.search(r"[\"”]\s*[;.,]?\s*$", t)
            continue
        if b["centred"] and re.search("ה?תש", t) and not re.match("(?:פרק|סימן)", t):
            main = law = find(re.sub("^חוק לתיקון ", "", t))
            if main:
                acts[act].add(main)
        if re.match(r"פרק [א-ת]", t) and len(t) < 160:
            chapter += 1
        if re.match(r"(?:פרק|סימן) [א-ת]", t) and len(t) < 160:
            part += 1
        own = owns[act]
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
                parts[part].add(law)
                acts[act].add(law)
                at = am.LEAD.match(t) or am.INSIDE.search(t[:120]) or (am.SIDE_TITLE.search(b["title"] or "") if b["section"] else None)
                if at:
                    own[at_section][law].add(at[1].split("(")[0])
                else:
                    own[at_section][law]
            if re.search(r"תחילת[וםןה] של (?:ה?הוראות|ה?סעיפים|אלה)[^.]{0,30}(?:אלה|להלן)", t) and not am.PUT.search(t[:200]):
                clauses.append(("LIST " + t, law, main, chapters[chapter], act))  # "ותחילתן של הוראות אלה ביום כינון הרשות:"
            if am.PUT.search(t) and re.search(r"[\"”]", t[am.PUT.search(t).end():][:3]) and not re.search(r"[\"”]\s*[;.,]?\s*$", t) or re.search(r"(?:יבוא|יבואו):?\s*$", t):
                quoted = True
        else:
            clauses.append((SIGNED.sub("", t), law, main, chapters[chapter] if "סימן זה" not in t[:60] else parts[part], act))

    halves = []  # "..., ואולם תחילתו של סעיף 5 ביום ...": two clauses in one
    for text, *where in clauses:
        text = SIGNED.sub("", text)
        cut = [text]
        while (m := re.search(r"[;,.] ?(?:(?:ו?אולם|על אף האמור),? ?(?=תחילת[וםןה] של )|(?=ותחילת[וםןה] של ))", cut[-1])) and (
                DATE.search(cut[-1][:m.start()]) or PERIOD.search(cut[-1][:m.start()]) or FIRST.search(cut[-1][:m.start()])):
            cut[-1:] = [cut[-1][:m.start()], re.sub("^ו", "", cut[-1][m.end():])]
        halves += [(c, *where) for c in cut]
    clauses = halves
    multi = len(names) > 1
    if act == 1:
        acts[1] |= set(names) - acts[0]
    if act > 1 and (homeless := set(names) - set().union(*acts.values())):  # the text names the law in a way that wasn't recognised
        biggest = max(acts, key=lambda a: len(acts[a]), default=1)
        nobody = [a for a in range(1, act + 1) if not acts[a]]
        if len(acts[biggest]) >= 5:
            acts[biggest] |= homeless
        elif len(homeless) == len(nobody) == 1:  # one law without a place, one place without a law: a law that changed its name
            acts[nobody[0]] |= homeless
        elif any(not acts[c[4]] for c in clauses):
            for i in homeless:
                out[i]["unclear"].append("?")
    several = act > 0  # the file can begin with the end of the law before
    excepted, settled = [], set()  # a day given to one law or chapter isn't moved by "this law starts on ..." at the end of the file

    def this(rest: str):
        return re.match(r"(?:פרק|סימן) זה", rest)
    for text, law, main, scope, act in clauses:
        text, own = joined(text), owns[act]
        if several and not acts[act]:
            continue
        if text.startswith("LIST "):
            for i in acts[act] if several else set(names):
                out[i]["unclear"].append(text[5:])
            continue
        m = re.match(rf"^\W*(?:\(\S{{1,4}}\) ?)*(?:(?:על אף|בכפוף ל)(?:האמור|הוראות| האמור| הוראות| ?סעי)[^,]*, ?)?תחילת[וםןה] (?:של )?(.*)$", text, re.S)
        rest = m[1] if m else text
        if re.match(r"(?:ה?סעיפים|ה?הוראות|אלה)\b[^.]{0,40}(?:אלה|להלן)|אלה\b", rest):  # the list follows, and can name any law of the file
            for i in acts[act] if several else set(names):
                out[i]["unclear"].append(text)
            continue
        whole = re.match(r"(?:חוק(?:[-־]יסוד)?|תיקון|פקודה) זה", rest)
        # "of this law, except sections 3 and 5": those have a clause of their own, or nobody knows
        rest_all, rest = rest, _END.sub("", rest)
        but = re.search(r",? למעט (.*?)(?:,|\s)(?= ?(?:ביום|ב[-–־]? ?1 |ב[-–]|\d+ (?:ימים|חודשים)|" + "|".join(NUMBERS) + "))", rest) if whole or this(rest) else None
        if but:
            rest = rest[:but.start()] + " " + rest[but.end():]
        this_chapter = this(rest)
        reach = acts[act] if whole and several else set(names) if whole else (scope or set(names)) if this_chapter else {law or main} - {None} or (acts[act] if several else set(names))
        begun = {out[i]["day"] for i in reach} if not whole else set()
        day = day_of(rest, published, begun.pop() if len(begun) == 1 else None)
        if whole or this_chapter:
            for i in reach:
                if whole and i in settled:
                    continue
                if day and not whole and sum(i in c for c in (parts if "סימן זה" in text[:60] else chapters).values()) > 1:
                    out[i]["unclear"].append(text)  # other chapters change this law too: which section is from which isn't told
                elif day and "למעט" not in rest:
                    out[i]["day"] = day
                    if not whole:
                        settled.add(i)
                    if but:
                        excepted.append((i, but[1], own, text))
                else:
                    if whole and not but and out[i]["day"] == published and (d := day_unless(rest_all, published)):
                        out[i]["day"] = d
                        out[i].setdefault("maybe", []).append(text)
                    out[i]["unclear"].append(text)
            continue
        # "חוק מיסוי מקרקעין, כנוסחו בחוק זה": a law by its name
        if (one := re.match(r"(?:הוראות )?((?:חוק|פקודת) .{5,120}?),? כנוסח[והן] ", rest)) and not re.search(r" ו(?:של )?(?:חוק|פקוד)", one[1]):
            known = find(re.sub(r"\([^()]*\)", "", one[1]))
            if known or multi:
                late = None if day else day_unless(rest_all, published)
                if known and (day or late) and not re.search("למעט|לם,? תחילת", rest_all):
                    out[known]["day"] = day or late
                    settled.add(known)
                if not known and " ה" in one[1][:9] and (law or main):  # a short name nobody explained
                    out[law or main]["unclear"].append(text)
                if known and (not day or re.search("למעט|לם,? תחילת", rest_all)):
                    out[known]["unclear"].append(text)
                    if late:
                        out[known].setdefault("maybe", []).append(text)
                continue
        # "סעיפים 24 ו-25 לחוק משק הגז הטבעי וסעיפים 119ו ו-261(ד) לחוק התכנון והבנייה, כנוסחם בחוק זה, חודשיים ..."
        pairs = re.findall(r"סעי(?:ף|פים) ([\d][^:;]*?) ל((?:חוק|פקודת) (?!העיקרי|זה)[^,;]{4,90}?)(?=,|;| ו(?:של )?ה?(?:ביטול )?סעי| כנוסח)", rest)
        if len(pairs) > 1 and "למעט" not in rest:
            for which, one_law in pairs:
                if known := find(re.sub(r"\([^()]*\)", "", one_law)):
                    if day and (numbers := sections_of(which)):
                        for n in numbers:
                            out[known]["sections"][n] = day
                    else:
                        out[known]["unclear"].append(text)
            continue
        # "סעיפים 4א ו-4ה לחוק העיקרי, כנוסחם ..." names sections of the law; "סעיף 3" a section of the amending law
        s = re.match(rf"סעי(?:ף|פים) ((?:קטן |קטנים )?.*?)(?= (?:לחוק|לפקודה|לפקודת|לתקנות)|,? (?:כנוסח|ביום|ב[-–]|הוא|היא|שלושים|\d+ (?:ימים|חודשים)|{'|'.join(NUMBERS)}))", rest)
        numbers = sections_of(s[1]) if s and "קטן" not in s[1] else []
        if day and numbers and "למעט" not in rest:
            tail = rest[s.end():]
            if re.match(r"\s*(?:לחוק|לפקוד)", tail):
                said = am.norm(re.sub(r"\([^()]*\)", "", tail[:200])).strip()
                known = next((i for n, i in order if bare(said).startswith("ל" + n)), None) or find(re.split(",| כנוסח", said[1:])[0])
                generic = re.match(r"\s*(?:לחוק העיקרי|לפקודה|לחוק ה\S+,)", tail)
                if not known and not generic and multi:
                    continue  # another law of the same file, which the site follows by its own record or doesn't have
                if generic and "לפקודה" in generic[0]:
                    near = next((i for i in (law, main) if i and names[i].startswith("פקוד")), None)
                else:
                    near = (main or law) if generic and "העיקרי" in generic[0] else law or main
                target = known or (near if generic else None) or (next(iter(names)) if not multi else None)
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
    for i, which, own, text in excepted:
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
    footers = Path(__file__).resolve().parents[2] / "data" / "history" / "published.json"
    read_there = json.loads(footers.read_text(encoding="utf-8")) if footers.exists() else {}
    for url, u in use.items():
        days = {read_there[url]} if url in read_there else {d for y, p in u["at"] if (d := published(y, p, book))}
        if len(days) != 1:
            count["no day of publication"] += 1
            out[url] = {"published": None, "at": sorted(u["at"]), "laws": {i: None for i in u["laws"]}}
            continue
        day = days.pop()
        if not am.is_digital(url) or not am._parsed(url).exists():
            count["no text"] += 1
            out[url] = {"published": day, "at": sorted(u["at"]), "laws": {i: None for i in u["laws"]}}
            continue
        laws = read(json.loads(am._parsed(url).read_text(encoding="utf-8")), u["laws"], day)
        for r in laws.values():
            count["unclear" if r["unclear"] else "sections" if r["sections"] else "later" if r["day"] != day else "at once"] += 1
        out[url] = {"published": day, "at": sorted(u["at"]), "laws": {i: {k: v for k, v in r.items() if v} for i, r in laws.items()}}
    (RAW / "effect.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(len(out), dict(count))


if __name__ == "__main__":
    main()
