"""Addresses of booklets in the search of the official gazette (רשומות), on the Ministry of Justice's site."""
from __future__ import annotations

import re

from israel.knesset import hebrew_year

SEARCH = "https://www.gov.il/he/departments/dynamiccollectors/gazette-official?skip=0"
# ספר החוקים (1) is left out: the search does not find the numbers that the source gives for it.
SERIES = {'ק"ת': 3, 'י"פ': 2, 'ק"ת מק"ח': 5}


def booklet_url(volume: str, number: str) -> str | None:
    """volume: ק"ת תשס"א. The search also finds numbers that contain the one asked for, so the years are given."""
    m = re.match(r"(.*?)\s*(תש\S*)$", volume.replace("״", '"').strip())
    series, year = (SERIES.get(m[1]), hebrew_year(m[2])) if m else (None, None)
    if not (series and year and number.isdigit()):
        return None
    return (f"{SEARCH}&FolderType={series}&BookletNum={int(number)}"
            f"&PublishDate_from={year - 3761}-01-01&PublishDate_to={year - 3760}-12-31")
