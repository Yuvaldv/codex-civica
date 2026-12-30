"""Addresses of booklets of the official gazette (רשומות), on the Ministry of Justice's site.

data/gazette/booklets.json names the PDF of every booklet that our pages cite and the gazette's index lists:
{series: {number: [year, document]}}. A booklet that is not in it gets the address of a search that finds it.
Left out are 23 booklets for which the index holds the file of the next one (found by the number printed in the file).

  python pipeline/israel/gazette.py    # after the list has grown: turns searches in our pages into links to the PDF
"""
from __future__ import annotations

import json
import re
import sys
from functools import cache
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from israel.knesset import hebrew_year  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
BOOKLETS = ROOT / "data" / "gazette" / "booklets.json"
SEARCH = "https://www.gov.il/he/departments/dynamiccollectors/gazette-official?skip=0"
FILES = "https://free-justice.openapi.gov.il/free/moj/portal/rest/searchpredefinedapi/v1/SearchPredefinedApi/Documents/"
# ספר החוקים (1) is left out: the search does not find the numbers that the source gives for it.
SERIES = {'ק"ת': 3, 'י"פ': 2, 'ק"ת מק"ח': 5}
IN_PAGES = re.compile(re.escape(SEARCH) + r"&FolderType=(\d)&BookletNum=(\d+)"
                      r"&PublishDate_from=(\d{4})-01-01&PublishDate_to=(\d{4})-12-31")


@cache
def booklets() -> dict:
    return json.loads(BOOKLETS.read_text(encoding="utf-8")) if BOOKLETS.exists() else {}


def address(series: int, number: int, first: int, last: int) -> str:
    """The PDF of the booklet published between the two years. Without one, a search: it also finds numbers
    that contain the one asked for, so the years are given."""
    year, document = booklets().get(str(series), {}).get(str(number), (0, ""))
    if first <= year <= last:
        return FILES + document
    return f"{SEARCH}&FolderType={series}&BookletNum={number}&PublishDate_from={first}-01-01&PublishDate_to={last}-12-31"


def booklet_url(volume: str, number: str) -> str | None:
    """volume: ק"ת תשס"א."""
    m = re.match(r"(.*?)\s*(תש\S*)$", volume.replace("״", '"').strip())
    series, year = (SERIES.get(m[1]), hebrew_year(m[2])) if m else (None, None)
    if not (series and year and number.isdigit()):
        return None
    return address(series, int(number), year - 3761, year - 3760)


# חש"ם 113, תשמ"ב (4.2.1982), עמ' 12
CITED = re.compile(r"""(?P<series>חש["״”]?[םמ]|ק["״”]ת|י["״”]פ)[ ](?P<number>\d+),?[ ]*(?:ה?תש[^\s,(]*)?[ ]*[)(]\d{1,2}[./]\d{1,2}[./](?P<year>\d{4}|\d\d)[)(]
                       (?:[ ]?,?[ ]?עמ['׳][ ]\d+)?""", re.X)
_LISTS = re.compile(r"\s*- (?:\*\*)?(?:פורסם|אומץ|תוק[נן]|תיקו[ןנ]|ת[\"״”]ט)")


def link_citations(body: str, heading: str) -> str:
    """The booklets that a bylaw names in its list of publications -> links to their PDF, where the gazette's index has them."""
    def link(m: re.Match) -> str:
        year = int(m["year"])
        year += 0 if year > 99 else 1900 if year > 40 else 2000
        series = {"ח": "4", "ק": "3", "י": "2"}[m["series"][0]]
        listed, document = booklets().get(series, {}).get(m["number"], (0, ""))
        return f"[{m[0]}]({FILES}{document})" if abs(listed - year) <= 1 else m[0]

    out, inside = [], False
    for line in body.split("\n"):
        if line.startswith("#"):
            inside = line == f"## {heading}"
        out.append(CITED.sub(link, line) if (inside or _LISTS.match(line)) and "](" not in line else line)
    return "\n".join(out)


def main() -> None:
    changed = direct = searches = 0
    for folder in ("laws", "regulations", "data/laws", "data/regulations"):
        for path in sorted((ROOT / folder / "israel").glob("*.*")):
            if path.suffix not in (".md", ".json"):
                continue
            text = path.read_text(encoding="utf-8")
            new = IN_PAGES.sub(lambda m: address(*map(int, m.groups())), text)
            if path.suffix == ".md":
                direct += new.count(FILES)
                searches += len(IN_PAGES.findall(new))
            if new != text:
                path.write_text(new, encoding="utf-8")
                changed += 1
    print(f"{changed} files changed; {direct} links to a PDF, {searches} to a search")


if __name__ == "__main__":
    main()
