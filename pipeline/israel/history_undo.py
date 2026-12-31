"""Takes an amendment back: the wording of a section before it, from the wording after it and the instructions in the booklet.

An instruction says what goes and what comes ("במקום "א" יבוא "ב"", "אחרי סעיף קטן (ג) יבוא: ..."). Taken backwards it needs the old
words, and its place in the new wording; if either is missing or the place is in doubt the answer is None, never a guess."""
from __future__ import annotations

import difflib
import re
import sys
from dataclasses import dataclass
from functools import cache
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from israel import amendments as am  # noqa: E402
from israel.history_effect import NUM, sections_of  # noqa: E402

Q = "\"”“״"
COMES = re.compile(r"(?:ייבוא|יבואו|יבוא|ייווסף|יווסף|יוסף|ייקרא|יקראו)")
_SUP = re.compile(r"<sup>.*?</sup>")
_ABBR = re.compile(rf"(?<=[א-ת])[{Q}](?=[א-ת](?![א-ת]))")  # the mark inside תשע"א, מע"מ
_SIGNED = re.compile(r"ראש הממשלה|נשיא המדינה|יוש[בר]ת? ראש הכנסת")


@dataclass
class Item:
    law: str | None
    sections: list[str]  # of the law that is amended; ["*"] = in every place
    text: str
    page: int
    own: str = ""  # the section of the booklet's law that says it


def key_of(name: str) -> str:
    """A name without what differs between writers: נקיון / ניקיון."""
    return re.sub(r"[^א-ת0-9]", "", re.sub("[וי]", "", re.sub(r"\[.*?\]|\(.*?\)|<.*?>", "", name)))


def clean(text: str) -> str:
    text = _SUP.sub("", text)
    return _ABBR.sub("״", text)


def _unquoted(text: str) -> bool:
    """The quotation that this text opened is still open."""
    return bool(re.search(rf"(?:יבוא|יבואו|ייבוא|ייווסף|יוסף|יקראו|ייקרא):?\s*$", text) or
                (m := list(COMES.finditer(text))) and re.match(rf"\s*[-–:]?\s*[{Q}]", text[m[-1].end():]) and not re.search(rf"[{Q}]\s*[;.,]?\s*$", text)
                or COMES.search(text) and re.search(rf"(?:יבוא|ייבוא): ?\d+[א-ת]", text) and not re.search(rf"[{Q}]\s*[;.,]?\s*$", text))


def items(blocks: tuple, names: dict[str, str], sole: str | None) -> list[Item]:
    """The instructions of a booklet. names: law id -> name; sole: the law whose own amendment this is ("תיקון מס' 5")."""
    keys = sorted(((key_of(n), i) for i, n in names.items() if key_of(n)), key=lambda x: -len(x[0]))

    def law_in(text: str) -> str | None:
        k = key_of(text)
        return next((i for n, i in keys if k.startswith(n)), None)

    out: list[Item] = []
    law, main, section = sole, sole, []
    opened = False
    title = own = ""
    for b in blocks:
        t = clean(b["text"]).strip()
        number = b["section"]
        if not number and (m := re.match(r"(\d{1,3})\. (?=(?:ב|אחרי |במקום |לפני )?(?:סעי|חוק|פקוד))", t)):
            number, t = m[1], t[m.end():]
        if _SIGNED.search(t) and len(t) < 260:
            opened = False
            continue
        if opened and number and (re.match(r"(?:תיקון|הוספת|החלפת|ביטול) ", b["title"] or "") or
                                  re.match(r"(?:ב(?:חוק|פקודת) |(?:ב|אחרי |במקום |לפני )סעי(?:ף|פים) \S+(?: \S+){0,4} ל(?:חוק העיקרי|פקודה))", t)):
            opened = False  # a new instruction: the end of the quotation was lost in the scan
        if opened:
            out[-1].text += "\n" + t
            opened = not re.search(rf"[{Q}]\s*[;.,]?\s*$", t)
            continue
        if out and not number and re.match(rf"[{Q}]|{NUM}\. ", t) and COMES.search(out[-1].text):  # the quotation goes on: another definition
            out[-1].text += "\n" + t
            opened = not re.search(rf"[{Q}]\s*[;.,]?\s*$", t)
            continue
        if number:
            section, title, own = [], b["title"] or "", number
        head = COMES.split(t)[0][:260]
        if m := re.match(r"\W*(?:\(\S{1,4}\)\s*)*ב?((?:חוק|פקודת|פקודה)[ :\-–־].*)", head):
            found = law_in(m[1])
            # "in this law", "in the principal law" stay with the law in hand
            if found or re.search(r"ה?תש[א-ת]*[״\"][א-ת]|, ?1\d\d\d", m[1][:200]):
                law, section = found, []
                if re.search("החוק העיקרי|להלן – הפקודה|להלן - הפקודה", t[:300]):
                    main = found
        elif m := re.search(r"סעי(?:ף|פים) [^,;–]{1,60}? (?:ל)((?:חוק|פקודת) (?!העיקרי|זה)[^;–]{3,120})", head):
            if found := law_in(m[1]):
                law = found
                if re.search("החוק העיקרי|להלן – הפקודה", t[:300]):
                    main = found
            elif re.search(r"ה?תש[א-ת]*״[א-ת]", m[1]):
                law = None
        elif re.search("לחוק העיקרי|בחוק העיקרי", head):
            law = main
        elif number and re.search(r"לפקודה", head):
            law = main or law
        ref = re.search(r"(?:^|[\s(])(?:ב|אחרי |במקום |לפני |ל)?סעי(?:ף|פים) (?!קט)((?:" + NUM + r"(?:\([^)]{1,4}\)\d?|(?:, | ו[-–־]?| עד | או )\([^)]{1,4}\)\d?)*(?:, | ו[-–־]?| עד | או )?)+)", " " + head)
        if ref:
            section = sections_of(re.sub(r"(?:, | ו[-–־]?| עד | או )?\([^)]{1,4}\)\d?", "", ref[1]))
        elif number and (m := re.search(r"(?:תיקון|הוספת|החלפת|ביטול) סעי(?:ף|פים) (.*)", title)):
            section = sections_of(m[1])
        out.append(Item(law, section, t, b["page"], own))
        opened = _unquoted(t) or bool(re.search(rf"(?:יבוא|יבואו|ייבוא):?\s*[{Q}]?(?:פרק|סימן|חלק) [^\n]{{1,90}}$", t))
        if number and title and not ref and not section and re.search("בכל מקום", head):
            out[-1].sections = ["*"]
    return out


@cache
def _tokens(text: str) -> tuple[tuple[str, int, int], ...]:
    out = []
    for m in re.finditer(r"[א-ת\w]+(?:[\"״”“׳'’´][א-ת\w]+)*", text):
        w = re.sub(r"[^א-ת0-9a-zA-Z]", "", m[0])
        w = re.sub("(?<=.)[וי]+(?=.)", "", w)
        out.append((w, m.start(), m.end()))
    return tuple(out)


_LINK = re.compile(r"\[\[(?:([^|\]]*)\|)?([^\]]*)\]\]")


def places(needle: str, text: str) -> list[tuple[int, int]]:
    """Where these words stand in a wording, whatever its links, marks and spelling (קרן/קרו is not spelling: letters must agree)."""
    want = [w for w, _, _ in _tokens(needle)]
    if not want:
        return []
    # the hidden side of a link is not read
    hidden = [(m.start(1), m.end(1)) for m in _LINK.finditer(text) if m[1] is not None]
    comments = [(m.start(), m.end()) for m in re.finditer(r"<!--.*?-->|<[^>]*>|\({2,3}.*?\){2,3}", text, re.S)]
    have = [t for t in _tokens(text) if not any(a <= t[1] < b for a, b in hidden + comments)]
    n = len(want)
    found = [(have[i][1], have[i + n - 1][2]) for i in range(len(have) - n + 1) if all(have[i + j][0] == want[j] for j in range(n))]
    return found or _nearly(want, have)


def _nearly(want: list[str], have: list) -> list[tuple[int, int]]:
    """A long passage with a word or two spelled in another way: one place, with the same first and last words."""
    n = len(want)
    if n < 10:
        return []
    blocks = [b for b in difflib.SequenceMatcher(None, want, [h[0] for h in have], False).get_matching_blocks() if b.size > 1]
    if not blocks or sum(b.size for b in blocks) < .9 * n:
        return []
    a, z = blocks[0].b - blocks[0].a, blocks[-1].b + n - blocks[-1].a
    if a < 0 or z > len(have) or abs(z - a - n) > .1 * n or have[a][0] != want[0] or have[z - 1][0] != want[-1]:
        return []
    return [(have[a][1], have[z - 1][2])]


def _scope(text: str, path: list[str]) -> tuple[int, int] | None:
    """The lines of (א)(2) in a section."""
    a, z = 0, len(text)
    for mark in path:
        lines = [m for m in re.finditer(r"^(:*) ?(?:-? ?)((?:\([^)]{1,4}\)\d? ?)+)", text, re.M) if a <= m.start() < z]
        hit = [m for m in lines if mark in re.findall(r"\([^)]{1,4}\)\d?", m[2])]
        if not hit:
            return None
        if len(hit) > 1:
            depth = min(len(m[1]) for m in hit)
            hit = [m for m in hit if len(m[1]) == depth]
            if len(hit) > 1:
                return None
        m = hit[0]
        later = [x.start() for x in lines if x.start() > m.start() and len(x[1]) <= len(m[1])]
        a, z = m.start(), min([z, *later])
    return a, z


def _cut(text: str, a: int, z: int) -> str:
    """The text without this part; a line that is left empty goes too."""
    begin = text.rfind("\n", 0, a) + 1
    if not re.search(r"[א-ת0-9]", text[begin:a]):
        end = text.find("\n", z)
        end = len(text) if end < 0 else end + 1
        if not re.search(r"[א-ת0-9]", text[z:end]):
            return text[:begin] + text[end:]
        return text[:begin] + text[z:].lstrip(" ;,.")
    # a bracket of a link that is cut in two
    left, right = text[:a], text[z:]
    if left.endswith("[[") and right.startswith("]]"):
        left, right = left[:-2], right[2:]
    left = re.sub(rf"[ ,]*[{Q}]?$", "", left)
    return left + (" " if re.match(r"[א-ת0-9(\[]", right) else "") + right


_PAIR = re.compile(rf"(במקום|אחרי|לפני) (?:המיל(?:ה|ים) |הפסקה |הקטע |הביטוי )?[{Q}]([^{Q}]{{1,400}}?)[{Q}],? ?(?:בכל מקום,? )?(?:יבוא|ייבוא|יבואו),?:? ?[{Q}](.*?)[{Q}](?=\s*(?:[;.,)]|$|ו?(?:במקום|אחרי|לפני|בסופ|המיל)|–|-))", re.S)
_END = re.compile(rf"(?:ב?סופ[והם]|בסיפה,?|בסופ[והם] של \S+)[^{Q}]{{0,30}}(?:יבוא|ייבוא|יבואו),?:? ?[{Q}](.*?)[{Q}](?=\s*(?:[;.,)]|$))", re.S)
_WHOLE = re.compile(rf"(?:אחרי|לפני) (?:סעיף קטן|סעיפים קטנים|פסקה|פסקת משנה|פסקת|ההגדרה|הגדרת|פרט|פסקאות)[^:]{{0,90}}?(?:יבוא|ייבוא|יבואו):?\s*[{Q}]?(.*?)[{Q}]?\s*[;.]?\s*$", re.S)
_ADDS_SECTION = re.compile(rf"(?:אחרי|לפני) (?:סעיף|סעיפים) {NUM}\S*(?: (?:לחוק|לפקודה)[^:]{{0,120}}?)?,? ?(?:יבוא|ייבוא|יבואו):?\s*(.*)$", re.S)


def added(all_items: list[Item], law: str, number: str) -> bool | None:
    """The section came with this amendment. None: it may have been there under another wording."""
    edited = any(it.law == law and number in it.sections and not re.search(rf"(?:אחרי|לפני) סעי(?:ף|פים) {re.escape(number)}(?![\w(])", it.text)
                 for it in all_items)
    for it in all_items:
        if it.law != law:
            continue
        gone = re.search(rf"במקום סעי(?:ף|פים) [^:]{{1,120}}?(?:יבוא|ייבוא|יבואו):?\s*(.*)$", it.text, re.S)
        if gone and number in it.sections:
            return None  # another wording stood under this number
        m = gone or _ADDS_SECTION.search(it.text) or re.search(rf"(?:אחרי|לפני) (?:פרק|סימן|חלק|סעיף)[^:]{{0,60}}?(?:יבוא|ייבוא|יבואו):?\s*(.*)$", it.text, re.S)
        if m and re.search(rf"(?:^|[\s{Q}]){re.escape(number)}\s?\.(?!\d)", m[1]):
            if gone and re.search(r"במקום סעי(?:ף|פים) (?!קט)", it.text[:m.start(1)]) and it.sections and not edited:
                return True  # "in place of sections 9 and 10: 8א, 8ב, 9, 10" - 8א is new
            return None if gone or re.match("במקום", m[0]) or re.search(r"במקום (?:סעי|פרק|סימן|חלק)", it.text[:m.start(1)]) or edited else True
    return False


def undo(all_items: list[Item], law: str, number: str, text: str) -> str | None:
    """The body of the section before the amendment. text: the body after it."""
    mine = [it for it in all_items if it.law == law and (number in it.sections or it.sections == ["*"])]
    if not mine:
        return None
    done = 0
    for it in reversed(mine):
        t = it.text
        if not COMES.search(t):
            if re.search(r"(?:בטל|יימחק|תימחק|יימחקו|יימחק|ימחק|בטלים|יסומן)", t):
                return None
            if re.search(r"כנוסח[והםן]|תקנות ראשונות|לעניין זה", t) and not re.match(rf"\W*[{Q}]", t):
                continue  # about the transition, not about the wording
            if not re.search(r"[-–:־—]\s*$", t):
                return None  # a line that belongs to something that wasn't read
            continue  # an opening line: "in section 16 -"
        several = [s for s in it.sections if s != "*"]
        paths = re.findall(r"סעי(?:ף|פים) " + re.escape(number) + r"((?:\([^)]{1,4}\)\d?)+)", t[:300]) + \
            ["".join(p) for p in [re.findall(r"(?:בסעיף קטן|בפסקה|בפסקת משנה) (\([^)]{1,4}\)\d?)", COMES.split(t)[0])] if p]
        path = re.findall(r"\([^)]{1,4}\)\d?", paths[0]) if len(paths) == 1 else []
        every = "בכל מקום" in t or it.sections == ["*"]
        rest = t
        found = [m for m in _PAIR.finditer(t)]
        ends = [m for m in _END.finditer(t)]
        operations = [(m.start(), m[1], m[2], m[3]) for m in found] + [(m.start(), "בסופו", "", m[1]) for m in ends if not any(a.start() <= m.start() < a.end() for a in found)]
        for m in [*found, *ends]:
            rest = rest.replace(m[0], " ")
        if not operations:
            m = _WHOLE.search(t)
            if not m or not m[1].strip():
                return None
            operations = [(m.start(), "אחרי", "", m[1])]
            rest = t[:m.start()]
        if COMES.search(rest) or re.search(r"בטל|יימחק|תימחק|ימחק|יסומן", rest):
            return None  # something else is said there
        for _, how, old, new in sorted(operations, reverse=True):
            at = places(new, text)
            if len(at) > 1 and path and (s := _scope(text, path)):
                at = [p for p in at if s[0] <= p[0] < s[1]]
            if len(at) > 1 and how in ("אחרי", "לפני") and old:
                near = [p for p in at if places(old, text[max(0, p[0] - len(old) * 2 - 30):p[0]] if how == "אחרי" else text[p[1]:p[1] + len(old) * 2 + 30])]
                at = near or at
            if not at or len(at) > 1 and not (every and how == "במקום"):
                if not at and it.sections == ["*"]:
                    continue  # one of many sections, and the words aren't in it
                return None
            for a, z in reversed(at):
                if how == "במקום":
                    text = text[:a] + old + text[z:]
                else:
                    text = _cut(text, a, z)
                done += 1
    return balanced(text) if done and whole(text) else None


def balanced(text: str) -> str:
    """Without the half of a link whose other half was taken out."""
    out, opened = [], None
    for part in re.split(r"(\[\[(?:[^|\]\[\n]*\|)?|\]\]|\n)", text):
        if part.startswith("[[") or part == "\n":
            if opened is not None:
                out[opened] = ""
            opened = len(out) if part != "\n" else None
            out.append(part)
        elif part == "]]":
            out.append(part if opened is not None else "")
            opened = None
        else:
            out.append(part)
    if opened is not None:
        out[opened] = ""
    return "".join(out)


ORDER = [*"אבגדהוזחטי", *("י" + c for c in "אבגד"), "טו", "טז", "יז", "יח", "יט", "כ"]


def employer(text: str) -> str | None:
    """The law of 2014 that put "מעסיק" for "מעביד" in every place of the labour laws. The verbs (להעסיק) were common before it: left alone."""
    before, n = re.subn(r"(?<![א-ת])([ושהכלמב]{0,4})מעסיק(ים|יהם|יו|יה|ם|ה|ו|י)?(?![א-ת])", lambda m: f"{m[1]}מעביד{m[2] or ''}", text)
    return before if n == 1 else None  # one of several could have been there before


def whole(text: str) -> bool:
    """The subsections follow each other: (א), (ב), (ב1), (ג). A letter that is missing was taken out by something that wasn't undone."""
    seen = [m[1] for m in re.finditer(r"^: ?\(([א-ת]{1,2})\d*\)", text, re.M)]
    at = [ORDER.index(x) for x in seen if x in ORDER]
    return not at or at[0] == 0 and all(b - a in (0, 1) for a, b in zip(at, at[1:]))

