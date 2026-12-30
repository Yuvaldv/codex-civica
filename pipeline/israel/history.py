"""The wording of a law on any day. First part: what an old version of the source page says in each section."""
from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

RAW = Path(__file__).resolve().parents[2] / "data" / "raw" / "israel" / "history"
HE = "א-ת"


def plain(text: str) -> str:
    """Only what is read: no links, marks of the editors, or differences of typing."""
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    text = re.sub(r"\[\[(?:[^|\]]*\|)?([^\]]*)\]\]", r"\1", text)
    text = re.sub(r"</?[a-zא-ת][^>]*>|'''|\{\{ש\}\}", " ", text)
    text = re.sub(r"\(תיקון: [^()]*(?:\([^()]*\)[^()]*)*\)", " ", text)
    text = re.sub("[\"'“”„״׳’‘´`]", "", text)
    return re.sub(rf"[^\w\d{HE}()%.]+", " ", text).strip()


def words(text: str) -> list[str]:
    return re.findall(rf"[\w{HE}]+", plain(text))


def units(text: str) -> dict[str, str]:
    """Section number, or the words of a heading -> its text, for the marks used since 2014."""
    out: dict[str, str] = {}
    under = ""
    for part in re.split(r"^(?=@|=)", text, flags=re.M)[1:]:
        first = part.split("\n", 1)[0]
        if part[0] == "=":
            under = plain(first.strip("= "))
            key = "# " + under
        else:
            m = re.match(rf"@\s*(\d+[{HE}]*\d*(?:\(\(?\(?[^)]*\)\)?\)?)?[{HE}]*\d*)\s*\.?", first)
            key = re.sub(r"[()]", "", m[1]) if m else "@ " + plain(first)
        while key in out:
            key += "+"
        out[key] = part
    return out


def units_2006(text: str) -> dict[str, str]:
    """The same for the page as it was written in 2006: '''145. title'''."""
    out: dict[str, str] = {}
    for part in re.split(r"^(?='''\s*\d|=)", text, flags=re.M)[1:]:
        first = part.split("\n", 1)[0]
        m = re.match(rf"'''\s*(\d+[{HE}]*\d*)\s*\.", first)
        key = m[1] if m else "# " + plain(first.strip("= "))
        while key in out:
            key += "+"
        out[key] = part
    return out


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
