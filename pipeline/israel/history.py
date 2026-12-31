"""The wording of a law on any day. First part: what an old version of the source page says in each section."""
from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

RAW = Path(__file__).resolve().parents[2] / "data" / "raw" / "israel" / "history"
KIND = "regulations" if sys.argv[1:2] == ["regulations"] else "laws"  # python pipeline/israel/history_pages.py regulations [id ...]
HE = "א-ת"
# What the editors of the source add beside the law: regulations that were made, slips, powers that passed to another minister.
REMARK = re.compile(r"\({2,3}<?:?\s*(?:<[^>]*>)?(?:פורס|ראו|ראה|במקור|לפי תקנות|סמכות|בתיקון מס|כך במקור|צ\"ל|הודעות על|החוק פורסם|ספרור|כפל|מתואם|התקופה הוארכה|שר הפנים הורה)"
                    r"(?:(?!\)\)).)*\){2,3}", re.S)


def plain(text: str) -> str:
    """Only what is read: no links, marks of the editors, or differences of typing."""
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    text = REMARK.sub(" ", text)
    text = re.sub(r"\[\[(?:[^|\]]*\|)?([^\]]*)\]\]", r"\1", text)
    text = re.sub(r"</?[a-zא-ת][^>]*>|'''|\{\{ש\}\}", " ", text)
    text = re.sub(r"\(תיקון: [^()]*(?:\([^()]*\)[^()]*)*\)", " ", text)
    text = re.sub("[\"'“”„״׳’‘´`]", "", text)
    return re.sub(rf"[^\w\d{HE}()%.]+", " ", text).strip()


def words(text: str) -> list[str]:
    return re.findall(rf"[\w{HE}]+", plain(text))


ORDINAL = {w: n for n, group in enumerate(("ראשונה", "שניה שנייה", "שלישית", "רביעית", "חמישית", "ששית שישית", "שביעית",
                                          "שמינית", "תשיעית", "עשירית"), 1) for w in group.split()}


class _Keys:
    """Names each part of the text so that the same part has the same name in every version."""

    def __init__(self) -> None:
        self.out: dict[str, str] = {}
        self.times: dict[str, int] = {}
        self.schedule = self.chapter = ""

    def heading(self, line: str) -> str:
        text = plain(line.strip("= "))
        text = re.sub(r"\(\(\(?.*?\)\)\)?", "", text).strip()
        if m := re.match(r"ה?תוספת\s+ה?(\S+)", text):
            self.schedule, self.chapter = f"t{ORDINAL.get(m[1], m[1])}:", ""
            return self.schedule + "#"
        if m := re.match(rf"(פרק|סימן|חלק)\s+([{HE}]+\s?\d*(?:[{HE}]\d?)?)(?=\s|$|\.)", text):
            number = m[2].replace(" ", "")
            if m[1] != "סימן":
                self.chapter = number
                return f"{self.schedule}#{m[1]} {number}"
            return f"{self.schedule}#{self.chapter}/{number}"
        return f"{self.schedule}# {text}"

    def add(self, key: str, part: str) -> None:
        n = self.times[key] = self.times.get(key, 0) + 1
        self.out[key + "+" * (n - 1)] = part


def units(text: str) -> dict[str, str]:
    """Name of a part -> its text, for the marks used since 2014. A section goes by its number, "t3:" stands for a schedule."""
    keys = _Keys()
    text = re.sub(rf"^(?=\d+[{HE}]*\d*\. [^\n]*\(תיקון: [^\n]*\)$)", "@ ", text, flags=re.M)  # a section that lost its mark
    for part in re.split(r"^(?=@|=)", text, flags=re.M)[1:]:
        first = part.split("\n", 1)[0]
        if part[0] == "=":
            keys.add(keys.heading(first), part)
            continue
        m = re.match(rf"@\s*(\d+(?:[{HE}]|\(+[{HE}]\)+|\d)*)\s*(?:\.|$)", first)
        if keys.out and re.match(r"@\s*(?:\S{1,6}\s+)?(?:\(תיקון: [^)]*\)\s*)?:?\s*\{\{טורים שווים", first):  # columns: they follow what is before them
            keys.out[next(reversed(keys.out))] += part
            continue
        number = re.sub(r"[()]", "", m[1]) if m else "@ " + plain(first)[:40]
        keys.add(keys.schedule + number, part)
    return keys.out


def units_2006(text: str) -> dict[str, str]:
    """The same for the page as it was written in 2006: '''145. title'''."""
    keys = _Keys()
    text = re.sub(rf"^(\d+[{HE}]+\. [^\n]*''')", r"'''\1", text, flags=re.M)
    for part in re.split(r"^(?='''\s*\d|=)", text, flags=re.M)[1:]:
        first = part.split("\n", 1)[0]
        m = re.match(rf"'''\s*(\d+[{HE}]*\d*)\s*\.", first)
        keys.add(keys.schedule + m[1] if m else keys.heading(first), part)
    return keys.out


def cited(part: str) -> list[tuple[int, str]]:
    """The amendments that the heading of a section names: [(Hebrew year, citation)]."""
    from israel.knesset import hebrew_year
    m = re.search(r"\((?:תיקון|תיקונים): (.*?)\)\s*(?::.*)?$", part.split("\n", 1)[0])
    out = []
    for c in (m[1].split(",") if m else []):
        c = re.sub("[״”“]", '"', c.strip()).replace("–", "-")
        if y := re.search(r'תש[א-ת"]*', c):
            out.append((hebrew_year(y[0]) or 0, c))
    return out
