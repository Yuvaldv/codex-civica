"""Every wording that a law had since 2006, worked out without rules by hand: the general form of history_dates.py.

It follows each section through all versions of the source page (history_fetch.py) and gives each change the day on which the
amendment that the section newly names took effect (history_effect.py). What can't be proved isn't guessed: a wording that is
missing has text None and unknown=True, and a day that needs a person's eye has a note.

  python pipeline/israel/history_follow.py [law ...]      a report; the pages are made by history_pages.py
  python pipeline/israel/history_follow.py regulations [id ...]      the same for regulations, whose booklets history_gazette.py reads"""
from __future__ import annotations

import html
import json
import lzma
import re
import sys
from collections import Counter
from dataclasses import dataclass, field, replace
from functools import cache
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from israel import amendments as am  # noqa: E402
from israel import convert  # noqa: E402
from israel import openlaw_parser as openlaw  # noqa: E402
from israel.history import KIND, RAW, units, words  # noqa: E402
from israel.history_dates import MARK, _patch, _patches, days_in, hunks, marks, next_day, unmarked  # noqa: E402
from israel.history_early import typing  # noqa: E402
from israel.knesset import hebrew_year  # noqa: E402

DATA = Path(__file__).resolve().parents[2] / "data" / "history"
FLOOR = "2006-07-20"
REG = KIND == "regulations"
NOTICES = "[הודעות]"
CACHE = RAW.parent / "regulations" if REG else convert.CACHE_DIR
KEPT = RAW / "regulations" if REG else RAW  # the versions of the source, and the days of effect
_REVISION = re.compile(r"<revision>\s*<id>(\d+)</id>.*?<timestamp>([^<]+)</timestamp>.*?<text[^>]*?(?:/>|>(.*?)</text>)", re.S)


@dataclass
class Wording:
    start: str
    text: str | None  # None: the section wasn't in the law, or (unknown) nobody can say what it said
    by: tuple[str, ...] = ()  # the amendments: keys of Law.acts
    what: str = ""  # an event that isn't an amendment
    note: str = ""
    unknown: bool = False


@dataclass
class Act:
    key: str
    name: str
    where: str
    url: str | None
    published: str | None
    day: str | None = None
    sections: dict[str, str] = field(default_factory=dict)
    unclear: list[str] = field(default_factory=list)
    maybe: list[str] = field(default_factory=list)  # of the unclear clauses, those that name a day and let a minister put it off


@cache
def effects() -> dict:
    out = json.loads((KEPT / "effect.json").read_text(encoding="utf-8"))
    hand = DATA / ("effect-hand-regulations.json" if REG else "effect-hand.json")
    for url, laws in (json.loads(hand.read_text(encoding="utf-8")) if hand.exists() else {}).items():
        for law, record in laws.items():
            for i in out[url]["laws"] if law == "*" else [law]:
                out[url]["laws"][i] = {"day": out[url]["published"], **record}
    return out


@cache
def _book() -> dict:
    from israel.history_effect import dates
    return dates()


@cache
def _files() -> dict[str, str]:
    """{"5774/600": the file}: some laws list an amendment without a link that others have."""
    out: dict[str, set] = {}
    for url, r in effects().items():
        for y, p in r.get("at", []):
            out.setdefault(f"{y}/{p}", set()).add(url)
    return {k: v.pop() for k, v in out.items() if len(v) == 1}


def cites(part: str) -> list[str]:
    """The citations in the heading of a section."""
    return list(_cites(part.split("\n", 1)[0]))


@cache
def _cites(head: str) -> list[str]:
    out = []
    for m in re.finditer(r"\((?:תיקון|תיקונים):? ((?:[^()]|\([^()]*\))*)\)", head):
        for c in re.sub(r"\(+.*?\)+", "", m[1]).split(","):
            c = re.sub("[״”“]", '"', c.strip()).replace("–", "-")
            if re.search(r'תש[א-ת"]*', c):
                out.append(c)
            elif REG and re.search("הודע", c):  # "[הודעות]": changed by every notice of new sums
                out.append(NOTICES)
    return out


def body_of(content: str) -> str:
    """The text of the law alone, without its list of amendments and its signatures."""
    try:
        return openlaw.split_page(content).body
    except openlaw.Unsupported:
        rest = content.replace("\r", "").split("<מקור>", 1)[1]
        return re.split(r"^<(?:פרסום|חתימות)>", re.sub(r"<!--.*?-->", "", rest, flags=re.S), flags=re.M)[0]


def alike(a: str, b: str) -> bool:
    x, y = Counter(words(a)), Counter(words(b))
    return sum((x & y).values()) > .6 * max(sum(x.values()), sum(y.values()), 1)


def plain_year(text: str) -> str:
    return re.sub(r"[\"״”“׳']|^ה(?=תש)", "", text)


NOTICE_KEYS: set[str] = set()  # of the regulation in hand: the amendments that are notices


@cache
def acts(law: str, content: str) -> tuple[dict[str, str], dict[str, Act]]:
    """The amendments as this version of the page lists them: {the citation used in the sections: key}, {key: Act}."""
    from israel.history_effect import published
    m = re.search(r"^<מקור>(.*?)^(?=@|=|:|__|<(?:מבוא|הקדמה)>|\{\|)", content, re.M | re.S)
    by_citation, out, count = {}, {}, Counter()
    try:
        entries = openlaw.parse_history(re.sub(r"<!--.*?-->", "", m[1], flags=re.S)) if m else []
    except openlaw.Unsupported:
        return {}, {}
    year, series = "", 'ק"ת' if REG else 'ס"ח'
    for n, a in enumerate(entries):
        if m := re.match(r'(ס"ח|ק"ת|י"פ|ע"ר|דמ"י|ח"א)', a.citation.strip()):
            series = m[1]  # the series is named once, and holds for what follows
        gazette = not REG and (series != 'ס"ח' or (a.title or "").startswith("צו "))
        if y := re.search(r"תש[א-ת\"״”]+", a.citation):
            year = plain_year(y[0])
        pages = re.findall(r"(?<![\d-])(\d+)(?![\d-])", re.sub(r"תש\S*", "", a.citation))
        if not year or not pages or series not in (('ק"ת', 'י"פ', 'ס"ח') if REG else ('ס"ח', 'ק"ת')):
            continue
        number = hebrew_year(year) or 0
        for page in pages:  # a list without titles names several amendments together: "תשע"ג, 35, 174, 193"
            url = a.url or (None if gazette or REG else _files().get(f"{number}/{page}"))
            record = effects().get(url or "", {})
            mine = (record.get("laws") or {}).get(law)
            mine = ((mine or {}).get("each") or {}).get(a.title or "", mine)
            key = f"{'ק״ת ' if gazette else ''}{number}/{pages[0] if a.title or a.url else page}"
            if REG and key in out and a.url and out[key].name != (a.title or ""):  # two amendments on one page
                key += "b" if f"{key}b" not in out else "c"
            if key not in out:
                day = record.get("published") or (published(number, int(page), _book()) if number and not gazette and not REG else None)
                if n and re.match("הודע", a.title or ""):
                    NOTICE_KEYS.add(key)
                else:
                    NOTICE_KEYS.discard(key)
                out[key] = Act(key, a.title or "", f"{series.replace(chr(34), '״') if REG else 'ק״ת' if gazette else 'ס״ח'} {year[:-1]}\"{year[-1]}, {page}", url, day,
                               (mine or {}).get("day") or day, (mine or {}).get("sections", {}), (mine or {}).get("unclear", []) if mine else ["?"] if number >= 5766 else [], (mine or {}).get("maybe", []))
            if n == 0 and len(entries) > 1:
                break  # the sections count the amendments of a year without the law itself, though it was made in that year
            group = ("קת " if gazette else "") + year
            count[group] += 1
            by_citation[group + (f"-{count[group]}" if count[group] > 1 else "")] = key
            if gazette and (a.title or a.url):
                break
    return by_citation, out


def named(part: str | None, by_citation: dict[str, str]) -> set[str]:
    """The amendments that the heading of a section names."""
    out = set()
    for c in cites(part or ""):
        if c == NOTICES:
            out |= {k for k in by_citation.values() if k in NOTICE_KEYS}
            continue
        c = re.sub(r"^(?:ק\"ת|ת\"ט)\s*", lambda m: "קת " if m[0].startswith("ק") else "ת\"ט ", c)
        c = ("קת " if c.startswith("קת ") else "") + plain_year(c.removeprefix("קת "))
        out.add(by_citation.get(c, "? " + c))
    return out


def versions(law: str, until: str) -> list[tuple[str, str]]:
    """[(day, text)] of the source page up to revision `until`: the last of each day, without those that were spoilt for a while."""
    xml = lzma.open(KEPT / "pages" / f"{law}.xml.xz").read().decode("utf-8", "ignore")
    found = [(int(i), t[:10], re.sub(r"\{\{הערה\|[^{}]*\}\}", "", html.unescape(x or ""))) for i, t, x in _REVISION.findall(xml) if int(i) <= int(until)]
    found = [f for f in found if re.search(r"^@", f[2], re.M) and "<מקור>" in f[2]]
    last = {}
    for i, day, x in found:
        last[day] = x
    out = list(last.items())
    sizes = [len(re.findall(r"^@", x, re.M)) for _, x in out]
    return [v for n, v in enumerate(out) if not (0 < n < len(out) - 1 and sizes[n] < .7 * min(sizes[n - 1], sizes[n + 1]))]


class Law:
    def __init__(self, law: str) -> None:
        self.id = law
        NOTICE_KEYS.clear()
        self.raw = json.loads((CACHE / f"{law}.json").read_text(encoding="utf-8"))
        self.report: list[tuple[str, str, str]] = []  # (what, section, words)
        self.acts: dict[str, Act] = {}
        self._parts: dict = {}
        self.lines: dict[str, list[Wording]] = {}
        self.pages = versions(law, self.raw["page"]["revision"])
        if not self.pages:
            raise ValueError("no versions")
        self.pages.append((self.pages[-1][0], self.raw["page"]["content"]))
        self.first = self.pages[0][0]
        self.oldest = units(body_of(self.pages[0][1]))
        self.newest = units(body_of(self.pages[-1][1])), acts(self.id, self.pages[-1][1])[0]
        self._follow()
        for key in self.lines:
            self._before(key)

    def touches(self, key: str, section: str) -> bool | None:
        """Whether the booklet of an amendment speaks of the section; None without a booklet."""
        from israel.history_undo import added
        url = self.acts[key].url if key in self.acts else None
        if not url or not _blocks(url, self.id, self.acts[key].name):
            return None
        number, what = section.rstrip("+"), instructions(self, key)
        return any(i.law == self.id and (number in i.sections or i.sections == ["*"]) for i in what) or added(what, self.id, number) is not False

    def meant(self, key: str, section: str) -> str:
        """The amendment that a heading names by its year alone, when the year had several: the only one that touches the section."""
        act = self.acts.get(key)
        if not act or ":" in section or section[0] in "@#":
            return key
        if self.touches(key, section) is not False:
            return key
        others = [k for k in self.acts if k != key and k.split("/")[0] == key.split("/")[0] and self.touches(k, section)]
        return others[0] if len(others) == 1 else key

    def corrected(self, section: str, names: set[str]) -> set[str]:
        """The amendments that a heading named, where the page has mended them since: "תשע\"ב-7" → "תשע\"ב-10".

        The newer name isn't always the right one, so it is taken only when the booklet of the older one doesn't touch the section."""
        now = named(self.newest[0].get(section), self.newest[1])
        out = set(names)
        for c in names - now if now else ():
            used = {k for w in self.lines.get(section, []) for k in w.by}
            same = [k for k in now - names - used if k.split("/")[0] == c.split("/")[0] and k in self.acts]
            if len(same) == 1 and self.touches(c, section) is False and self.touches(same[0], section) is not False:
                out = out - {c} | {same[0]}
                self.report.append(("mended citation", section, f"{c} → {same[0]}"))
        return out

    def day(self, key: str, section: str) -> tuple[str | None, str]:
        """From when a change by this amendment holds in this section, and a note when that isn't certain."""
        act = self.acts.get(key)
        if not act or not act.published:
            return None, ""
        number = section.split(":")[-1].rstrip("+")
        if number in act.sections:  # two clauses may name it, each for another part of it
            again = any(re.search(rf"(?<![\dא-ת.(]){re.escape(number)}(?![\dא-ת])", re.split("כנוסח|ביום|בתום|מיום", c)[0].split("למעט")[0]) for c in act.unclear)
            return act.sections[number], "unclear" if again else ""
        doubts = [c for c in act.unclear if concerns(c, section, self, key)]
        if not doubts:
            return act.day or act.published, ""
        if len(doubts) == 1 and "למעט" not in doubts[0] and (d := _said(doubts[0], act.published)):
            return d, ""
        return act.day or act.published, "postponed" if act.maybe and all(c in act.maybe for c in doubts) else "unclear"

    def parts(self, kind: str, name: str) -> set[str]:
        """The sections of a chapter, as the law stands today."""
        if not self._parts:
            at: dict[str, str] = {}
            for k in units(body_of(self.pages[-1][1])):
                if ":" in k:
                    break
                if m := re.match(r"#(פרק|חלק) (\S+)", k):
                    at[m[1]] = m[2]
                    if m[1] == "חלק":
                        at.pop("פרק", None)
                elif k[0] not in "#@":
                    for one in at.items():
                        self._parts.setdefault(one, set()).add(k.rstrip("+"))
        return self._parts.get((kind, re.sub("['׳]", "", name)), set())

    def _follow(self) -> None:
        before: dict[str, str] = {}
        cites_: dict[str, set[str]] = {}
        latest = acts(self.id, self.pages[-1][1])[1]  # an older list may lack the link to the booklet
        for n, (seen, content) in enumerate(self.pages):
            by_citation, found = acts(self.id, content)
            self.acts.update(found | {k: a for k, a in latest.items() if k in found or n == 0})
            body = units(body_of(content))
            self._renamed(before, body, cites_)
            for key in dict.fromkeys([*before, *body]):
                a, b = before.get(key), body.get(key)
                names = named(b, by_citation) if b else set()
                if n == 0:
                    self.lines[key] = [Wording(FLOOR, b)]
                    cites_[key] = names
                    continue
                if key not in self.lines:
                    self.lines[key] = [Wording(FLOOR, None)]
                if a is not None and b is not None and (a == b or words(a) == words(b) and marks(a) == marks(b)):
                    self.lines[key][-1].text = b
                    # a citation that joins with no change of a word belongs to a change made before
                    cites_[key] = cites_.get(key, set()) | names
                    continue
                if a is None and b is None:
                    continue
                self._change(key, seen, a, b, names - cites_.get(key, set()) if b else set(), names)
                cites_[key] = cites_.get(key, set()) | names
            before = body
        self.cited = cites_

    def _renamed(self, before: dict[str, str], body: dict[str, str], cites_: dict) -> None:
        """A part that has another name now, but says the same: "schedule" that became "first schedule", an item with no number."""
        came = [k for k in body if k not in before]
        for old in [k for k in before if k not in body]:
            new = next((k for k in came if alike(before[old], body[k]) and ("#" in k) == ("#" in old)), None)
            if new is None:
                continue
            came.remove(new)
            before[new] = before.pop(old)
            if new in self.lines:  # both names were used at some time
                continue
            self.lines[new] = self.lines.pop(old)
            cites_[new] = cites_.pop(old, set())

    def _by_words(self, key: str, seen: str, changed: list[tuple[str, str]]) -> str | None:
        """The amendment whose booklet has the words that came into the section, when its heading doesn't name it."""
        number = key.split(":")[-1]
        put = max((q for _, q in changed), key=lambda q: len(q.split()), default="")
        if len(put.split()) < 4:
            return None
        put = "".join(put.split()[:12])
        found = []
        for c, act in self.acts.items():
            if act.url and act.published and FLOOR <= act.published <= seen and put in _booklet(act.url, self.id, act.name):
                here = any(i.law == self.id and number in i.sections for i in instructions(self, c))
                found.append((here, act.published, c))
        return max(found)[2] if found else None

    def _change(self, key: str, seen: str, a: str | None, b: str | None, new: set[str], names: set[str]) -> None:
        line = self.lines[key]
        last = line[-1]
        days = {}
        new = {self.meant(c, key) for c in self.corrected(key, new)}
        for c in new:
            day, note = self.day(c, key)
            if day:
                days[c] = (day, note)
        late = {c: d for c, d in days.items() if d[0] >= FLOOR}
        changed = hunks(a, b)
        said = " ; ".join(f"{p[:60]} → {q[:60]}" for p, q in changed[:3])
        gone, came = marks(a or "") - marks(b or ""), marks(b or "") - marks(a or "")
        if not late and (gone or came) and a and b:  # the start or the end of a wording that the source had marked
            starts = {d for m in gone if re.search("החל|מיום .*(?:יוחלף|תוחלף)|יוחלף|תוחלף|^מיום|בטל", m) for d in days_in(m)}
            ends = {next_day(d) for m in gone if re.search("עד|יפקעו|תוקפ", m) and not re.search("החל מיום", m) for d in days_in(m)[-1:]}
            near = sorted(d for d in starts | ends if last.start < d <= next_day(seen))
            if near:
                line.append(Wording(near[-1], b, what="start" if near[-1] in starts else "end"))
                return
            if unmarked(a) == unmarked(b):
                last.text = b
                return
        if late:
            order = sorted({d for d, _ in late.values()})
            who = tuple(sorted(late, key=lambda c: (late[c][0], len(c), c)))
            note = "unclear" if any(n for _, n in late.values()) else ""
            if came and any(days_in(m) for m in came):  # the page says itself what holds from when
                order = [max(min(self.acts[c].published for c in late), min(order))]
            if len(order) > 1 and order[0] > last.start:  # two amendments in one step: what held between them isn't known
                for n, d in enumerate(order[:-1]):
                    line.append(Wording(d, None, tuple(c for c in who if late[c][0] == d), unknown=True))
                line.append(Wording(order[-1], b, tuple(c for c in who if late[c][0] == order[-1]), note=note))
                self.report.append(("two at once", key, said))
                return
            day = order[-1]
            if day > last.start:
                line.append(Wording(day, b, who, note=note))
            elif day == last.start:
                last.text, last.by = b, tuple(dict.fromkeys([*last.by, *who]))
                last.unknown = False
            else:
                self._back(key, a, b, day, who)
            return
        if (a is None) != (b is None):
            if a is None and last.start == FLOOR and len(line) == 1 and last.text is None:
                last.text = b  # a section that the source had left out, or cut in another way
                self.report.append(("came", key, said))
            elif b is None:
                line.append(Wording(max(seen, next_day(last.start)), None, unknown=False, what="gone"))
                self.report.append(("went", key, said))
            else:
                line.append(Wording(max(seen, next_day(last.start)), b, what="came"))
                self.report.append(("came again", key, said))
            return
        small = all(typing(p, q) or len((p + " " + q).split()) <= 3 for p, q in changed)
        if not small and (c := self._by_words(key, seen, changed)):
            self.report.append(("found by its words", key, f"{seen} {c} {said}"))
            day, note = self.day(c, key)
            if day > last.start:
                line.append(Wording(day, b, (c,), note=note))
            elif day == last.start:
                last.text = b
            else:
                self._back(key, a, b, day, (c,))
            return
        if any(len(p.split()) > 3 and re.search("פקע|בוטל|נמחק|בטל", q) and len(q.split()) < 12 for p, q in changed) and seen > last.start:
            line.append(Wording(seen, b, what="lapsed", note="unclear"))
            self.report.append(("lapsed", key, f"{seen} {said}"))
            return
        unnamed = [c for c in new if c.startswith("?")]
        if not small or unnamed:
            self.report.append(("unnamed" if unnamed else "no citation", key, f"{seen} {' '.join(unnamed)} {said}"))
        self._back(key, a, b, FLOOR, ())
        # The source changed whole phrases and named no amendment: most often a slip mended, but nobody can be sure.
        if any(len(p.split()) > 7 or len(q.split()) > 7 for p, q in changed if not typing(p, q)) and unmarked(a) != unmarked(b):
            for w in line:
                w.note = w.note or "mended"

    def _back(self, key: str, a: str, b: str, start: str, who: tuple[str, ...]) -> None:
        """A change that the source entered late: every wording since the day `start` gets it."""
        line = self.lines[key]
        if a is None or b is None:
            line[-1].text = b
            if who:
                self.report.append(("late section", key, start))
            return
        if who and not any(w.start == start for w in line):
            n = max(i for i, w in enumerate(line) if w.start < start) if line[0].start < start else 0
            line.insert(n + 1, replace(line[n], start=start, by=who, what="", note=""))
        line[-1].text = b
        for patch in _patches(a, b):
            for w in line[:-1]:
                if w.start < start or not w.text:
                    continue
                if (text := _patch(w.text, patch)) is not None:
                    w.text = text
                elif who:  # an amendment that can't be put where it belongs
                    w.text, w.unknown = None, True
                    self.report.append(("late, no place", key, " ".join(patch[1])[:60] + " → " + " ".join(patch[2])[:60]))

    def _before(self, key: str) -> None:
        """The wordings between 2006 and the first version of the page, back from the amendments that this one named."""
        line = self.lines[key]
        text = line[0].text
        # The heading of a schedule names the amendments of what stands under it; that of a chapter only those of its title.
        if text is None or "#" in key and not re.fullmatch(r"t\w+:#\+*", key) or key[0] == "@" and not REG:
            return
        first = self.pages[0][1]
        names = {self.meant(c, key) for c in self.corrected(key, named(self.oldest.get(key), acts(self.id, first)[0]))}
        steps = []
        for c in names:
            day, note = self.day(c, key)
            if day and FLOOR < day <= max(self.first, line[0].start) and not any(w.start <= day for w in line[1:]):
                steps.append((day, c, note))
        out = []
        for day, c, note in sorted(steps, reverse=True):
            if out and out[-1].start == day:
                out[-1].by += (c,)
                now = undone(self, key, c, now) if now is not None else None
                continue
            back = "undone" if out and now else ""  # not read anywhere: put together from the booklets
            out.append(Wording(day, text if not out else now, (c,), note=f"{note} {back}".strip(), unknown=bool(out) and now is None))
            now = undone(self, key, c, text if len(out) == 1 else now) if len(out) == 1 or now is not None else None
        if out:
            absent = now == ""
            line[0:1] = [Wording(FLOOR, None if absent else now, note="undone" if now else "", unknown=now is None), *reversed(out)]
            for w in line:
                if w.text == "":
                    w.text, w.unknown = None, False


@cache
def _blocks(url: str, law: str, title: str = "") -> tuple:
    """The booklet of an amendment; for a regulation only the act that amends it, in the terms of a law."""
    if REG:
        from israel.history_gazette import act_for, as_law, entries
        name, files = entries(law)
        titles = files.get(url, ())
        return tuple(as_law(act_for(url, name, title if title in titles else "", titles) or [], name))
    p = am._parsed(url) if am.is_digital(url) else None
    return tuple(json.loads(p.read_text(encoding="utf-8"))) if p and p.exists() else ()


@cache
def _booklet(url: str, law: str, title: str = "") -> str:
    return "".join(words(" ".join(b["text"] for b in _blocks(url, law, title))))


@cache
def _title(law: str) -> str:
    name = json.loads((CACHE / f"{law}.json").read_text(encoding="utf-8"))["page"]["title"]
    if REG:
        from israel.history_gazette import law_name
        return law_name(name)
    return name


def _said(clause: str, published: str) -> str | None:
    """The day of a clause about certain sections or a chapter: "תחילתו של פרק שני1 לחוק העיקרי, 12 חודשים מיום הפרסום"."""
    from israel.history_effect import day_of
    m = re.search(r"תחילת[וםןה] (?:של )?(.*)$", clause, re.S)
    return day_of(m[1], published) if m and not re.match(r"\W*(?:ה?חוק|תיקון|פקודה|פרק|סימן|הוראות) זה", m[1]) else None


def _key(name: str) -> str:
    from israel.history_undo import key_of
    return key_of(re.split(r",? ?ה?תש", name)[0])


def excepted(text: str) -> tuple[set[str], set[str]]:
    """The sections that a start clause leaves out, of the law and of the amending act: "סעיף 3(א1) לחוק העיקרי, כנוסחו בסעיף 2 לחוק זה,
    וסעיף 4(א) לחוק העיקרי" → ({"3", "4"}, {}); "סעיפים 5 ו–8" → ({}, {"5", "8"})."""
    from israel.history_effect import sections_of
    text = re.split(r",? (?:ביום|במועד|בתום|מיום|\d+ (?:ימים|חודשים)|(?:שלושים|שישים|תשעים) ימים|חודש(?:יים)? מ|שנה מ)", re.sub(r",? ?ו?(?:למעט )?האמור בסעי\S+ קט\S+ \S+", "", text))[0]
    out: tuple[set[str], set[str]] = (set(), set())
    for part in re.split(r"(?<![א-ת])(?:ו|שב)?(?=סעי(?:ף|פים) (?!קט))", text)[1:]:
        numbers = re.split(r",? ?(?:כנוסח|כתיקונ|כאמור)| ל(?:ה?חוק|ה?פקוד|תיקון)", part)[0]
        main = re.search(r"כנוסח|כתיקונ| ל(?:ה?חוק(?! זה)|ה?פקוד(?!ה זו))", part)
        out[0 if main else 1].update(sections_of(re.sub(r"^סעי\S+ ", "", numbers)))
    return out


def concerns(clause: str, key: str, law: Law, act: str) -> bool:
    """Whether a clause about the start of effect, whose day can't be told, may be about this section."""
    if "תיקון הטעו" in clause:
        return False
    from israel.history_effect import joined
    clause = joined(clause)
    said = re.search(r"תחילת[וםןה] (?:של )?(.*?)(?:,? (?:כנוסח|כאמור|יהיה|תהיה|יהיו|ביום|בתום|במועד|לעניין|חודש|שנה|שנתיים|שלוש|ארבע|חמי?ש|שי?שה?|\d+ (?:ימים|חודשים))|$)", clause, re.S)
    if not said:
        return True
    from israel.history_effect import sections_of
    subject, number = said[1], key.split(":")[-1].rstrip("+")
    whole = re.match(r"\W*(?:ה?חוק|תיקון|פקודה|פרק|סימן|הוראות) זה", subject)
    # another law by its name: "תחילתו של חוק עובדים זרים", "פרק ח'3 לחוק ניירות ערך"
    mine = _key(_title(law.id))
    laws = [m[1] for m in re.finditer(r"(?:^|[ ל])((?:חוק|פקודת) (?!העיקרי|זה\b)[א-ת][^,()]{4,})", subject + " " + (clause[said.end(1):][:0]))]
    if laws and not whole and not any(_key(x).startswith(mine[:18]) or mine.startswith(_key(x)[:18]) for x in laws):
        return False
    if whole and "למעט" in subject and law.acts[act].day != law.acts[act].published:
        left = subject.split("למעט", 1)[1]  # the day of the rest is known; the doubt is about these
        of_law, of_act = excepted(clause[said.start(1):].split("למעט", 1)[1])
        if of_law and not re.search("פרק|סימן|חלק|תוספת", left):
            own = {i.own for i in instructions(law, act) if i.law == law.id and number in i.sections and i.own}
            return number in of_law or bool(of_act and (not own or own & of_act))
        numbers = sections_of(left)
        if numbers and not re.search("פרק|סימן|חלק|קט[ןנ]|תוספת", left):
            if re.search("לחוק|לפקוד", left):
                return number in numbers
            own = {i.own for i in instructions(law, act) if i.law == law.id and number in i.sections and i.own}
            return not own or bool(own & set(numbers))
        return True
    if whole:
        return True
    subject = subject.split("למעט", 1)[0]
    named_ = re.findall(r"(פרק|חלק) (?!זה)([א-ת]+['׳]?\d*)(?=[ ,]|$)", subject)
    if named_ and ":" not in key and "לחוק העיקרי" in clause + subject and all(law.parts(k, n) for k, n in named_):
        if any(number in law.parts(k, n) for k, n in named_):
            return True
        alone = re.search(r"סעי(?:ף|פים) (?!קט)(.*)", subject)
        return bool(alone) and number in sections_of(re.split("פרק|חלק|סימן", alone[1])[0])
    if re.match(r"(?:פרט|פרטים|ה?תוספת)\b", subject):
        return ":" in key
    # several things, one after the other: "של ההגדרה "הלוואה" שבסעיף 3(ט)(1) לפקודה, כנוסחה בסעיף 1(1) לחוק זה, ... ושל סעיף 85א לפקודה"
    if re.match("ה?הגדר|פסק|סעי(?:ף|פים) קט", subject):
        rest = re.sub(r",? ?כ(?:נוסח|תיקונ|אמור)\w* ב(?:סעיף|סעיפים|פסקה|פרט|חוק)(?: [^,]*)?", "", clause[said.start(1):])
        rest = re.split(r",? (?:ביום|במועד|בתום|\d+ ימים|שי?שה חודשים|שנה מיום)", rest)[0]
        if re.search(r"(?:,| ו)של ", rest):
            all_ = [sections_of(x) for x in re.findall(r"סעי(?:ף|פים) (?!קט)(.*?)(?= ל(?:חוק|פקוד)|,? ו?של |$)", rest)]
            return not all_ or not all(all_) or any(number in x for x in all_)
    # "ההגדרה "התקופה המזכה" שבסעיף 1 לחוק העיקרי"
    places = re.match(r"(?:הוראות |ביטול |הוספת |תיקון |(?:ה?הגדר(?:ה|ת|ות)|פסקה|פסקאות|פסקת|סעי(?:ף|פים) קט(?:ן|נים)) .{0,200}?(?<![א-ת])ש?[בל])?סעי(?:ף|פים) (?!קט)(.*)", subject, re.S)
    if not places:
        return True
    numbers, _, of = places[1].partition(" ל")
    found = sections_of(numbers)
    if not found or re.search("פרק|סימן|חלק", numbers):
        return True
    if of and not re.match(r"ה?(?:חוק|פקודה|תיקון) (?:זה|זו)", of) or re.match(r",? ?כנוסח\w* ב(?:סעיף|פסקה|פרט)", clause[said.end(1):]):  # "סעיף 2א, כנוסחו בסעיף 2 לחוק זה": 2א is of the law itself
        return number in found
    if number in found and not of and not re.match("סעי|הור|ביט|הוס|תיק", subject.strip()):  # "פסקאות (2) ו־(3) שבסעיף 5א(ד) האמור": of either
        return True
    into = rf'(?:^|יבוא:?)\W*{re.escape(number)}\.'  # the section itself, as it is put in: "אחרי סעיף 148 לחוק העיקרי יבוא: 148א. ..."
    own = {i.own for i in instructions(law, act) if i.law == law.id and i.own and (number in i.sections or re.search(into, i.text, re.M))}
    return not own or bool(own & set(found))


_ITEMS: dict = {}


def instructions(law: Law, act: str) -> list:
    """What the booklet of this amendment tells to do. (An amendment of this law is called "תיקון מס' 5"; of another, by its name.)"""
    from israel.history_undo import items
    a = law.acts[act]
    own = REG or re.match(r"(?:תיקון|ת\"ט)(?!.* ל(?:חוק|פקוד))", a.name)
    at = (a.url, law.id if own else None, a.name if REG else "")
    if at not in _ITEMS:
        names = {i: _title(i) for i in ([] if REG else effects().get(a.url, {}).get("laws", {}))} | {law.id: _title(law.id)}
        _ITEMS[at] = items(_blocks(a.url, law.id, a.name), names, at[1])
    return _ITEMS[at]


def undone(law: Law, key: str, act: str, text: str) -> str | None:
    """The wording before an amendment: "" when the section came with it, None when the booklet doesn't tell."""
    from israel.history_undo import added, employer, undo
    if not law.acts[act].url or not _blocks(law.acts[act].url, law.id, law.acts[act].name) or ":" in key:
        return None
    number = key.rstrip("+")
    what = instructions(law, act)
    head, _, body = text.partition("\n")
    if "להחלפת המונח מעביד" in law.acts[act].name:
        before = employer(body)
        return None if before is None else _without(head, law, act) + "\n" + before
    came = added(what, law.id, number)
    if came is None:
        return None
    if came:  # a section that was amended before had been there
        by_citation = acts(law.id, law.pages[-1][1])[0] | acts(law.id, law.pages[0][1])[0]
        names = cites(head)
        return "" if names and named(f"@ (תיקון: {names[0]})", by_citation) == {act} else None
    before = undo(what, law.id, number, body)
    return None if before is None else _without(head, law, act) + "\n" + before


def _without(head: str, law: Law, act: str) -> str:
    """The heading as it was: without the citation of the amendment that is taken back."""
    by_citation = acts(law.id, law.pages[-1][1])[0] | acts(law.id, law.pages[0][1])[0]
    names = cites(head)
    left = [c for c in names if named(f"@ (תיקון: {c})", by_citation) != {act}]
    return re.sub(r"\s*\((?:תיקון|תיקונים): .*", "", head) + (f" (תיקון: {', '.join(left)})" if left else "")


if __name__ == "__main__":
    total = Counter()
    for i in sys.argv[1 + REG:] or sorted(p.stem.split(".")[0] for p in (KEPT / "pages").glob("*.done")):
        try:
            law = Law(i)
        except Exception as e:  # noqa: BLE001
            print(i, "FAILED", repr(e)[:200])
            total["failed"] += 1
            continue
        c = Counter(w for w, *_ in law.report)
        all_ = [w for line in law.lines.values() for w in line]
        steps = Counter("unknown" if w.unknown else "note" if w.note else "ok" for line in law.lines.values() for w in (line if len(line) > 1 else []))
        total.update(steps)
        total.update({"report " + k: v for k, v in c.items()})
        print(i, law.first, len(law.lines), dict(steps), dict(c), law.raw["page"]["title"][:40])
    print(total)
