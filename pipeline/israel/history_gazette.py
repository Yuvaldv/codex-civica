"""The booklets that amended regulations, in the terms in which the booklets of laws are read, and from which day each amendment holds.

A booklet of the regulations ("קובץ התקנות") holds several acts, one after the other, and each amends other regulations. acts() cuts
it, act_for() finds the one that amends a certain regulation, and as_law() puts it in the terms of a law ("תקנה 5 לתקנות העיקריות" →
"סעיף 5 לחוק העיקרי") so that history_effect.py and history_undo.py can read it. What stands in quotation marks is never touched.

  python pipeline/israel/history_gazette.py      writes data/raw/israel/history/regulations/effect.json, in the form of history_effect.py"""
from __future__ import annotations

import datetime as dt
import json
import re
import sys
from collections import Counter, defaultdict
from functools import cache
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from israel import openlaw_parser as openlaw  # noqa: E402
from israel.history import RAW  # noqa: E402
from israel.history_booklets import path_of  # noqa: E402
from israel.history_effect import DATE, MONTHS, SETS, day_of, plus, read  # noqa: E402
from israel.history_undo import key_of  # noqa: E402
from israel.knesset import _GEMATRIA, hebrew_year  # noqa: E402

REGULATIONS = RAW.parent / "regulations"
FILE = RAW / "regulations" / "effect.json"
Q = "\"”“״"
KINDS = r"(?:תקנות|צו|כללים|כללי|הודעה|הודעת|אכרזה|אכרזת|הכרזה|הכרזת|הוראות|מבחנים|מבחני|החלטה|החלטת|תקנון|היתר|נוהל|הנחיות|הנחיית|קביעה|קביעת|רשימה|רשימת|תנאים|תנאי|הסכם)"
_MONTHS = ("תשרי", "חשוון", "כסלו", "טבת", "שבט", "אדר", "ניסן", "אייר", "סיוון", "תמוז", "אב", "אלול")
_HEBREW = r"([א-ל][\"'׳״]?[א-ט]?[\"'׳״]?) ?ב?(מרחשו+ן|חשו+ן|תשרי|כסלי?ו|טבת|שבט|אדר(?: ?(?:[אב][\"'׳]?|ראשון|שני))?|ניסן|אייר|סיוו?ן|תמוז|אב|אלול) (ה?תש[א-ת\"״׳']+)"
_SIGNED = re.compile(rf"(?:(?<=[.;:])|(?<=[.;:][{Q}]))\s+(?:\(חמ [^)]*\)\s*)?{_HEBREW} ?\([^()]*\d{{4}}\).*$", re.S)


def _new_year(year: int) -> int:
    """The day number of 1 Tishri."""
    months = (235 * year - 234) // 19
    parts = 12084 + 13753 * months
    day = months * 29 + parts // 25920
    return day + 1 if (3 * (day + 1)) % 7 < 3 else day


def _first(year: int) -> int:
    before, at, after = _new_year(year - 1), _new_year(year), _new_year(year + 1)
    return at + (2 if after - at == 356 else 1 if at - before == 382 else 0)


_EPOCH = dt.date(2023, 9, 16).toordinal() - _first(5784)


def gregorian(day: int, month: str, year: int) -> str:
    """"י"ח", "אייר", 5772 → 2012-05-10"""
    leap = (7 * year + 1) % 19 < 7
    length = _first(year + 1) - _first(year)
    days = [30, 30 if length % 10 == 5 else 29, 29 if length % 10 == 3 else 30, 29, 30, *([30, 29] if leap else [29]), 30, 29, 30, 29, 30, 29]
    month = re.sub(r"^מר", "", month).replace("וו", "ו").replace("כסליו", "כסלו")
    name = month.split(" ")[0]
    at = [m.replace("וו", "ו") for m in _MONTHS].index("אדר" if name.startswith("אדר") else name)
    if leap and (at > 5 or name.startswith("אדר") and re.search("ב|שני", month[3:])):
        at += 1
    return dt.date.fromordinal(_EPOCH + _first(year) + sum(days[:at]) + day - 1).isoformat()


@cache
def blocks_of(url: str) -> tuple:
    p = path_of(url)
    return tuple(map(_mended, json.loads(p.read_text(encoding="utf-8")))) if p.exists() else ()


def _mended(b: dict) -> dict:
    """The titles of some booklets have another dash, and their brackets the wrong way round:
    "צו הכניסה לישראל) הוראת שעה() תיקון(, התשס"ז―2007"."""
    text = (b["text"] or "").replace("―", "–")
    text = re.sub(r"\) ?(\d{1,2} ב[א-ת]+ \d{4}) ?\(", r" (\1)", text)
    if b["centred"] and re.match(r"[^()]*\)[^()]*\(", text):
        text = text.translate(str.maketrans("()", ")("))
        text = re.sub(r" ?\( ?", " (", re.sub(r" ?\)", ")", text))
    if b["centred"] and re.match(r"[א-ת] [א-ת]+ ", text) and re.match(rf"{KINDS} ", text[0] + text[2:]):
        text = text[0] + text[2:]  # a large first letter: "ת קנות מס הכנסה"
    return {**b, "text": text}


SLIPS: dict[str, str] = {}  # booklets that carry the year before, as those around them prove: {url: the day}


def slips(urls: list[str]) -> dict[str, str]:
    """A booklet of the regulations is later than the one with the number before it. One that is a year too early for its number,
    and would be in its place a year later, was printed with the wrong year."""
    known = sorted((int(n), d, u) for u in urls if blocks_of(u) and "ילקוט" not in blocks_of(u)[0]["text"] and "מכס" not in blocks_of(u)[0]["text"]
                   for d, n in [front(u)] if d and n)
    out = {}
    for i in range(3, len(known) - 3):
        n, day, url = known[i]
        around = sorted(d for _, d, _ in known[i - 3:i] + known[i + 1:i + 4])
        if known[i + 3][0] - known[i - 3][0] < 120 and day < plus(around[0], -200, "ימים"):
            top = re.search(_HEBREW, re.sub(r"\s+", " ", " ".join(b["text"] for b in blocks_of(url)[:6])))
            later = gregorian(sum(_GEMATRIA.get(c, 0) for c in top[1]), top[2], (hebrew_year(top[3]) or 0) + 1) if top else ""
            if around[1] <= later <= around[-2]:
                out[url] = later
    return out


@cache
def front(url: str) -> tuple[str | None, str | None]:
    """(the day of publication, the number of the booklet), as its first page says."""
    top = re.sub(r"\s+", " ", re.sub(r"</?sup>", " ", " ".join(b["text"] for b in blocks_of(url)[:6] if b["page"] == 1)))
    top = re.sub(r"תעש(?=[\"״])", "תשע", top)  # a slip that some booklets have
    m = re.search(_HEBREW, top)
    if not m:  # a scan: "ילקוט הפרסומים 5486 30 בינואר 2006"
        if (d := DATE.search(top[:200])) and (n := re.search(r"(?<!\d)(\d{4,5})(?!\d)", top)):
            return f"{int(d[3]):04}-{MONTHS[d[2]]:02}-{int(d[1]):02}", n[1]
        return None, None
    number = next(iter(re.findall(r"(?<![\d-])(\d{4,5})(?!\d)", top[m.end():m.end() + 30]) + re.findall(r"(?<![\d-])(\d{4,5})(?!\d)", top[:m.start()][-60:])), None)
    try:
        day = gregorian(sum(_GEMATRIA.get(c, 0) for c in m[1]), m[2], hebrew_year(m[3]) or 0)
    except (ValueError, IndexError):
        return None, number
    return (day if "2005" < day < "2028" else None), number


def is_title(b: dict) -> bool:
    t = b["text"]
    if b["centred"] and len(t) < 160 and re.match(r"\W*(?:הודעה|הודעות|הכרזה|אכרזה|החלטה|מינוי|הסמכה|אצילת|העברת|ביטול|היתר|הסכם|הוראות) (?:בדבר|על|לפי|ל|כללי|של|ב)", t):
        return True  # a notice in the gazette of notices has no year in its title
    return bool(b["centred"] and len(t) < 400 and re.search(r"ה?תש[א-ת]*[\"״”'׳]?[א-ת]?\s?[-–־ ]+\s?\d{4}", t) and
                re.match(rf"\W*(?:תיקון טעו\S* ב?)?{KINDS}(?=[ ,])", t) and t.strip()[0] not in Q)


_OPENS = re.compile(r"(?:\(חמ [^)]*\) ?)?(?:בתוקף סמכות|בהתאם לסמכות)")


def acts(url: str) -> list[list[dict]]:
    out: list[list[dict]] = []
    opened = False
    for b in blocks_of(url):
        if is_title(b) and b["page"] > 1 or re.match(r"תיקון(?:י)? טעו(?:ת|יות)", b["text"]) and b["centred"]:
            out.append([])
            opened = False
        elif out and _OPENS.match(b["text"]):  # each act opens so, once: a second one means that a title wasn't recognised
            if opened and not re.search(r"(?:יבוא|יקרא)\W*$", out[-1][-1]["text"]):
                out.append([out[-1].pop()] if out[-1][-1]["centred"] else [])
            opened = True
        if out:
            out[-1].append(b)
    return [a for a in out if a]


def bare(name: str) -> str:
    """The name without its kind and its year: צו הפיקוח ... , התשפ"ו-2026."""
    name = re.split(r",? ?(?<![א-ת])ה?תש(?:[א-ת]{0,2}[\"״”׳']+[א-ת]|[א-ת]{1,3}(?=[-–־]\d{4}))(?=[-–־ ,]|$)", name)[0]  # not "תשלומים"
    name = re.sub(r" הישנות$|\s*\((?:תש[א-ת\"״]+|\d{1,4})\)$", "", name)  # what the source adds, to tell old from new
    return re.sub(rf"^\W*(?:תיקון טעו\S* )?ב?{KINDS}(?= )", "", name).strip(" ,")


def amended(name: str) -> str:
    """"תקנות התעבורה (תיקון מס' 7)" → "תקנות התעבורה"."""
    return re.sub(r"\s*\((?:תיקון|תיקונים|הוראת שעה|מס[׳'])[^()]*\)", "", name)


RENAMED = {  # the source changed the name since, by more than act_for() can tell: {its name there: its name in the booklets}
    "תקנות ניירות ערך (פרטי התשקיף וטיוטת תשקיף – מבנה וצורה)": "תקנות ניירות ערך (פרטי התשקיף, מבנהו וצורתו)",
    "תקנות ביטוח בריאות ממלכתי (תשלומים לחברת הדואר)": "תקנות ביטוח בריאות ממלכתי (תשלומים לבנק הדואר)",
}
_NOTICE = re.compile(r"\W*(?:הודע|עדכון|תיאום)")


def _plain(title: str) -> str:
    """A title without its years: what tells two amendments of one regulation from each other."""
    return _letters(re.sub(r"\[[^\]]*\]|,? ?(?<![א-ת])ה?תש[א-ת]{0,2}[\"״”׳']+[א-ת](?:[-–־]\d{4})?", "", title))


def _one_of(same: list[list[dict]], name: str, title: str, titles: tuple[str, ...]) -> list[dict]:
    """A booklet may hold several amendments of one regulation, each with its own day: the one that the source calls `title`, by what the
    act calls itself, else by its place among them. When it can't be told, they are read as one."""
    if len(same) > 1 and title and titles.count(title) < 2:
        called = [a for a in same if _plain(a[0]["text"]).endswith(_plain(title)) and
                  _plain(a[0]["text"]).removesuffix(_plain(title))[-12:] == _plain(name)[-12:]]
        if len(called) == 1:
            return called[0]
        if len(same) == len(titles) and title in titles:
            return same[titles.index(title)]
    return [b for a in same for b in a]


def act_for(url: str, name: str, title: str = "", titles: tuple[str, ...] = ()) -> list[dict] | None:
    """The act of the booklet that amends this regulation: by its title, else by the opening words, else the only one that names the
    regulation anywhere. `title` is what the source calls the amendment, `titles` all those of this regulation in the booklet."""
    found = acts(url)
    if re.match(KINDS, title) and len(title) > 30 and len(whole := [a for a in found if _plain(a[0]["text"]) == _plain(title)]) == 1:
        return whole[0]  # the source gives the whole name of the act
    name = name if name not in RENAMED or any(_overlap(_stems(name), _stems(amended(a[0]["text"]))) > .9 for a in found) else RENAMED[name]
    if len(titles) > 1 and len(found) > 1 and len({bool(_NOTICE.match(t)) for t in titles}) == 2 and title:
        # a notice of new sums beside an amendment of the same regulation: each is looked for among its own kind
        found = [a for a in found if bool(re.match(r"\W*(?:הודע|עדכון)", a[0]["text"])) == bool(_NOTICE.match(title))]
        if not found:
            return None
        titles = tuple(t for t in titles if bool(_NOTICE.match(t)) == bool(_NOTICE.match(title)))
    full = _letters(re.sub(r"[()]", " ", bare(name)))
    if len(full) < 10:  # "תקנות המכס": with its kind
        full = _letters(name)
    exact = [a for a in found if _letters(re.sub(r"[()]", " ", bare(amended(a[0]["text"])))) == full or _letters(amended(a[0]["text"])) == full]
    if strict := [a for a in found if _letters(amended(re.split(r",? ?(?<![א-ת])ה?תש[א-ת]{0,2}[\"״”]", a[0]["text"])[0])) == _letters(name)]:
        exact = strict
    if exact:
        return _one_of(exact, name, title, titles)
    if not found:
        whole = [b for b in blocks_of(url) if b["page"] > 1]
        return whole if whole and full[-20:] in _letters(" ".join(b["text"] for b in whole)) else None
    texts = [[_letters(" ".join(b["text"] for b in a[part])) for a in found] for part in (slice(0, 4), slice(0, None))]
    # "לתקנות מס ערך מוסף, התשל"ו" isn't "לתקנות מס ערך מוסף (הגדלת סכומי קנסות), התשמ"ד"
    for pattern in (re.escape(full) + "ה?תש", re.escape(full), re.escape(full[-20:]) if len(full) > 30 else None):
        for level in texts if pattern else ():
            inside = [a for a, t in zip(found, level) if re.search(pattern, t)]
            if len(inside) == 1:
                return inside[0]
            if inside and pattern.endswith("תש"):
                return _one_of(inside, name, title, titles) if len(inside) == 2 else None
    if len(found) == 1 and "טעו" not in found[0][0]["text"]:
        return found[0]
    # "הבלו על הדלק", "(שבח, מכירה ורכישה)": a name with a word more or less, when no other act is nearly as close
    want = _stems(name)
    close = sorted(((_overlap(want, _stems(amended(a[0]["text"]))), -n) for n, a in enumerate(found)), reverse=True)
    if len(want) > 2 and close[0][0] >= .75 and (len(close) == 1 or close[1][0] < close[0][0] - .15):
        return found[-close[0][1]]
    # a regulation that was renamed since: "כללי ההגבלים העסקיים (פטור סוג לכבילות נלוות למיזוגים)" is now "כללי התחרות הכלכלית (...)"
    if len(about := _about(name)) > 2:
        same = [a for a in found if _overlap(about, _about(amended(a[0]["text"]))) >= .8]
        if len(same) == 1 and not any(a is not same[0] and _overlap(want, _stems(amended(a[0]["text"]))) > .4 for a in found):
            return same[0]
    return None


def _about(name: str) -> set[str]:
    """The words in brackets, that say what a regulation is about."""
    return _stems("תקנות " + " ".join(re.findall(r"\(([^()]*)\)", re.sub(r"\((?:תיקון|הוראת שעה|מס[׳'])[^()]*\)", "", name))))


def _stems(name: str) -> set[str]:
    return {re.sub("^[והבלמ](?=...)", "", w) for w in (_letters(x) for x in re.split(r"[\s()–,-]+", bare(name))) if len(w) > 1}


def _overlap(a: set[str], b: set[str]) -> float:
    return len(a & b) / max(len(a | b), 1)


def _letters(text: str) -> str:
    text = text.translate(str.maketrans("ךםןףץ", "כמנפצ"))  # גפ"ם, גפ"מ
    return re.sub(r"[^א-ת0-9]", "", re.sub("[וי]", "", re.sub(r"<[^>]*>", "", text)))


_TERMS = [(re.compile(p), r) for p, r in (
    (rf"(?<![א-ת])([ובלמשכה]{{0,3}})(?:ה?{KINDS}) (?:אלה|אלו|זה|זו|זאת)(?![א-ת])", r"\1חוק זה"),
    (rf"(?<![א-ת])([ובלמשכ]{{0,3}})ה{KINDS} העיקרי(?:ות|ים|ת)?(?![א-ת])", r"\1החוק העיקרי"),
    (rf"(?<![א-ת])([ובלמשכ]{{0,3}}){KINDS} העיקרי(?:ות|ים|ת)?(?![א-ת])", r"\1חוק העיקרי"),
    (r"(?<![א-ת])([ובלמשכה]{0,3})תקנת משנה", r"\1סעיף קטן"), (r"(?<![א-ת])([ובלמשכה]{0,3})תקנות משנה", r"\1סעיפים קטנים"),
    (r"(?<![א-ת])([ובלמשכה]{0,3})(?:תקנה|כלל|מבחן)(?= \d)", r"\1סעיף"), (r"(?<![א-ת])([ובלמשכה]{0,3})(?:תקנות|כללים|מבחנים)(?= \d)", r"\1סעיפים"),
    (r"פרסומ[ןהם](?![א-ת])", "פרסומו"),
    (r"כנוסח[ןהם](?= בחוק זה)", "כנוסחו"),
)]


def _terms(text: str, own: str) -> str:
    for pattern, new in _TERMS:
        text = pattern.sub(new, text)
    if own:
        text = re.sub(rf"(?<![א-ת])([ובלמשכ]{{0,3}}){own}(?= [א-ת])(?! (?:משנה|אלה|אלו|זה|זו))", r"\1חוק", text)
        text = re.sub(rf"(?<![א-ת])([ובל])(?:{own})(?=\s*(?:[,–;.]|-\s|$))", r"\1חוק", text)
    return text


def _outside(text: str, own: str) -> str:
    """The terms of a law, but not inside quotation marks. A mark inside a word (תשע"א) isn't one."""
    out, at, quoted = [], 0, False
    for m in re.finditer(rf"(?<![א-ת0-9])[{Q}]+|[{Q}]+(?![א-ת0-9])", text):
        out.append(text[at:m.start()] if quoted else _terms(text[at:m.start()], own))
        out.append(m[0])
        at = m.end()
        opens = re.match(r"[א-ת0-9(]", text[at:at + 1]) and not re.search(r"[א-ת0-9).;,]$", text[:m.start()])
        quoted = bool(opens) if m[0] in Q else quoted if len(m[0]) % 2 == 0 else not quoted
    out.append(text[at:] if quoted else _terms(text[at:], own))
    return "".join(out)


_COMES = re.compile(rf"(?:יי?בוא|יבואו|יי?ווסף|יוסף|יי?קרא|יקראו)[^{Q}]{{0,12}}:?\s*$")


_STARTS = re.compile(rf"\W*(?:\d+\. ?)?(?:\([א-ת\d]\) ?)?תחילת[ןםוה]? של (?:ה?{KINDS}) (?:אלה|אלו|זה|זו|זאת)(?![א-ת])")


def as_law(act: list[dict], name: str) -> list[dict]:
    """The act in the terms of a law, without the signature at its end."""
    kind = re.match(KINDS, name.strip())
    own = "|".join(sorted({kind[0], *{"תקנות": ["תקנות"], "צו": ["צו"], "כללי": ["כללי", "כללים"], "כללים": ["כללי", "כללים"], "הודעת": ["הודעת", "הודעה"],
                                    "אכרזת": ["אכרזת", "אכרזה"]}.get(kind[0], [])}, key=len, reverse=True)) if kind else ""
    own = f"(?:{own})" if own else ""
    out, opened = [], False
    for n, b in enumerate(act):
        text = re.sub(r"\s*<sup>[^<]*</sup>", "", b["text"])
        text = _SIGNED.sub("", " " + text)[1:] if re.search(r"\(\d{1,2} ב", text) else text
        if re.match(rf"\W*{_HEBREW} ?\([^()]*\d{{4}}\)", text):
            text, opened = "", False
        # until when it holds, and what another clause says, don't move the day on which it starts
        text = re.sub(r"[;,]? (?:ו?תוקפ[וםןה] (?:הוא )?עד|(?:הצו|התקנות|הכללים) יעמדו? בתוקפ[וםן] עד|והוא יעמוד בתוקפו עד) [^.;]*", "", text)
        text = re.sub(r", (?:למעט|בכפוף ל)(?: ?ה?אמור)? ?ב(?:תקנת משנה|סעיף קטן|תקנות משנה|סעיפים קטנים) [^,]{3,20},", "", text) if "תחיל" in text[:14] else text
        title = _terms(b["title"] or "", own)
        if opened and b["section"] and (re.match(r"(?:תיקון|הוספת|החלפת|ביטול|תחילה|תחולה|הוראת|הוראות) ?", title)):
            opened = False  # the end of the quotation was lost in the file
        if opened and n and _STARTS.match(text) and not _COMES.search(act[n - 1]["text"]) and not re.search(rf"[{Q}]\s*[;.,]?\s*$", text):
            opened = False  # so here: this is how the act itself ends
        if opened:
            opened = not re.search(rf"[{Q}]\s*[;.,]?\s*$", text)
        else:
            text = _outside(text, own)
            tail = [m for m in re.finditer(r"(?:יי?בוא|יבואו|יי?ווסף|יוסף|יי?קראו?):?", text)]
            opened = bool(_COMES.search(text)) or bool(tail) and bool(re.match(rf"\s*[-–:]?\s*[{Q}]", text[tail[-1].end():])) and \
                not re.search(rf"[{Q}]\s*[;.,]?\s*$", text)
        if text.strip():
            out.append({**b, "text": text, "title": title or b["title"]})
    return out


def law_name(name: str) -> str:
    """The name of the regulation, as as_law() writes it."""
    return "חוק " + bare(name)


def notice(act: list[dict], published: str) -> tuple[str | None, str]:
    """The day of a notice (new sums, by the index) that stands in its opening words: "מיום ט"ו בטבת התש"ע (1 בינואר 2010) נוסח התוספת".
    Returns (day, the words); no day: they don't say, or say several."""
    text = re.sub(r"\s*<sup>[^<]*</sup>", "", " ".join(b["text"] for b in act[1:6]))
    text = _SIGNED.sub("", text)
    text = re.split(r"(?:יבוא|יהיה|הוא|כדלקמן|כלהלן|יבואו|כמפורט)\s*:", text)[0]
    days = {f"{int(y):04}-{MONTHS[m]:02}-{int(d):02}" for d, m, y in
            (DATE.search(x).groups() for x in re.findall(r"(?:החל ב|ב|מ|החל מ)יום [^()]{0,40}\([^()]*\d{4}\)", text) if DATE.search(x))}
    day = days.pop() if len(days) == 1 else None
    if day and abs((dt.date.fromisoformat(day) - dt.date.fromisoformat(published)).days) > 800:
        day = None  # the date of the index or of the law, not of the start
    return day, text[:400]


def effect(url: str, name: str, titles: tuple[str, ...] = ()) -> dict:
    """{"day", "sections", "unclear", "maybe"} of one regulation in a booklet, in the form of history_effect.py. When the booklet amends it
    several times, "each" has them by title, and what holds for an amendment that goes by another title is known only if they agree."""
    if len(titles) < 2:
        return _effect(url, name, *titles)
    each = {t: _effect(url, name, t, titles) for t in titles}
    records = list(each.values())
    if all(r == records[0] for r in records):
        return records[0]
    return {"day": records[0]["day"], "unclear": ["?"], "each": each}


def _effect(url: str, name: str, title: str = "", titles: tuple[str, ...] = ()) -> dict:
    published = SLIPS.get(url) or front(url)[0]
    if not published:
        return {}
    if re.match(r"ת\"ט|תיקון טעו", title):  # a slip of the printer, mended: it moves no day
        return {"day": published}
    act = act_for(url, name, title, titles)
    if act is None:
        return {"day": published, "unclear": ["?"]}
    parts = [a for a in acts(url) if any(a[0] is b for b in act)]
    if len(parts) > 1:  # several that couldn't be told apart: only a day they share is known
        days = [_start(a, name, published) for a in parts]
        return days[0] if all(d == days[0] for d in days) else {"day": published, "unclear": ["?"]}
    return _start(act, name, published)


def _start(act: list[dict], name: str, published: str) -> dict:
    law = as_law(act, name)
    record = read(law, {"x": law_name(name)}, published)["x"]
    text = act[0]["text"]
    sets = any(SETS.match(b["text"]) or re.search("תחיל", b["title"] or "") for b in law)
    if re.match(r"\W*(?:הודע|אכרז|הכרז)", text) and not sets:
        day, words = notice(act, published)
        if day:
            record["day"] = day
        else:
            record["unclear"].append(words)
    own = [t for b in law if (t := re.sub(r"^\W*(?:תחילה(?: ותחולה)? )?(?:\d+\. ?)?(?:\(א\) ?)?", "", b["text"])) and re.match(r"תחיל[תה][ןםוה]? של חוק זה", t)]
    if own and record["day"] == published and not record["sections"] and not record["unclear"]:
        # read() passed it over, as a part of something quoted or of another act printed along
        days = {None if "למעט" in t else day_of(t, published) for t in own}
        if len(days) == 1 and None not in days:
            record["day"] = days.pop()
        else:
            record["unclear"] += [t[:400] for t in own]
    if not sets and not record["unclear"]:
        for b in law:  # a start that stands in another form: "תקנות אלה ייכנסו לתוקף ביום ..."
            if re.search(r"חוק זה [^.]{0,40}(?:ייכנס|יכנס|תוקפו מיום|תחולתו מיום)|(?:ייכנסו?|יכנסו?|תיכנס) לתוקף|תוקפו של חוק זה מ", b["text"]) and '"' not in b["text"][:3]:
                record["unclear"].append(b["text"][:400])
    return {k: v for k, v in record.items() if v}


@cache
def entries(regulation: str) -> tuple[str, dict[str, tuple[str, ...]]]:
    """(its name, {url: what the source calls its amendments in that booklet}), of the amendments since 2006."""
    page = json.loads((REGULATIONS / f"{regulation}.json").read_text(encoding="utf-8"))["page"]
    try:
        history = openlaw.parse_history(openlaw.split_page(page["content"]).history)
    except (openlaw.Unsupported, KeyError):
        return page["title"], {}
    year, out = 0, {}
    for n, a in enumerate(history):
        year = hebrew_year(a.citation) or year
        if n and year >= 5766 and a.url:
            out[a.url] = (*out.get(a.url, ()), a.title or "")
    return page["title"], out


def uses() -> dict[str, dict[str, tuple[str, tuple[str, ...]]]]:
    """{url: {regulation: (its name, what it calls the amendments)}} of the amendments since 2006."""
    out: dict[str, dict[str, tuple[str, tuple[str, ...]]]] = defaultdict(dict)
    for p in sorted(REGULATIONS.glob("[0-9]*.json")):
        name, files = entries(p.stem)
        for url, titles in files.items():
            out[url][p.stem] = (name, titles)
    return out


def _one(at: tuple[str, dict[str, tuple[str, tuple[str, ...]]]]) -> tuple[str, dict | None]:
    url, names = at
    if not blocks_of(url):
        return url, None
    day, number = front(url)
    return url, {"published": SLIPS.get(url) or day, "number": number, "at": [], "laws": {i: effect(url, *n) or None for i, n in names.items()}}


def main() -> None:
    from concurrent.futures import ProcessPoolExecutor
    out, count = {}, Counter()
    SLIPS.update(slips(list(uses())))
    print("the year on the front page was wrong:", {front(u): d for u, d in SLIPS.items()})
    with ProcessPoolExecutor(4) as pool:
        for url, record in pool.map(_one, uses().items(), chunksize=20):
            if not record:
                count["no file"] += 1
                continue
            out[url] = record
            for r in (x for r in record["laws"].values() for x in ((r or {}).get("each") or {"": r}).values()):
                count["no day of publication" if not r else "act not found" if r.get("unclear") == ["?"] else "unclear" if r.get("unclear") else
                      "sections" if r.get("sections") else "at once" if r["day"] == record["published"] else "later" if r["day"] > record["published"] else "earlier"] += 1
    FILE.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(len(out), dict(count))


if __name__ == "__main__":
    main()
