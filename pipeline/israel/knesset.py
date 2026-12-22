"""Knesset OData: which amendments does the official register list for a law?"""
from __future__ import annotations

import re

from common.law_model import Amendment
from israel.web import get_json

ODATA = "https://knesset.gov.il/Odata/ParliamentInfo.svc"
ORIGINAL = 6012  # BindingType of the enacting bill itself

OMNIBUS_SPAN = 400  # gazette pages

_GEMATRIA = dict(zip("אבגדהוזחטיכלמנסעפצקרשת",
                     [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 20, 30, 40, 50, 60, 70, 80, 90, 100, 200, 300, 400]))
_FINAL = str.maketrans("ךםןףץ", "כמנפצ")


def _all(entity: str, flt: str) -> list[dict]:
    rows: list[dict] = []
    while True:
        page = get_json(f"{ODATA}/{entity}", {"$format": "json", "$filter": flt,
                                              "$top": 100, "$skip": len(rows)})["value"]
        rows += page
        if len(page) < 100:
            return rows


def register(law_id: str) -> list[dict]:
    """Every published bill that amended the law: name, publication date, gazette page."""
    bindings = _all("KNS_LawBinding", f"IsraelLawID eq {int(law_id)} and BindingType ne {ORIGINAL}")
    ids = sorted({b["LawID"] for b in bindings})
    bills: list[dict] = []
    for i in range(0, len(ids), 20):
        bills += _all("KNS_Bill", " or ".join(f"BillID eq {n}" for n in ids[i:i + 20]))
    return [{"id": b["BillID"], "name": b["Name"], "date": (b["PublicationDate"] or "")[:10],
             "page": b["PageNumber"]} for b in bills]


def hebrew_year(text: str) -> int | None:
    """תשפ"ד -> 5784"""
    m = re.search(r"תש[א-ת]*[\"״']?[א-ת]*", text)
    if not m:
        return None
    return 5000 + sum(_GEMATRIA.get(c, 0) for c in m.group(0).translate(_FINAL))


def pending_amendments(registered: list[dict], history: list[Amendment]) -> list[Amendment]:
    """Registered amendments newer than everything the text's own history accounts for.

    The two systems share no identifier, so bills are matched by year and gazette page.
    For an omnibus bill the register gives its first page while the text cites the page
    of the relevant clause, so older non-matches prove nothing and are not reported; a
    newer one counts as covered if the text cites a page shortly after the bill begins.
    """
    cited: set[tuple[int, int]] = set()
    for a in history:
        year = hebrew_year(a.citation)
        for page in re.findall(r"(?<=, )\d+", a.citation) if year else []:
            cited |= {(year - 3761, int(page)), (year - 3760, int(page))}

    bills = [(r["date"], int(r["date"][:4]), int(r["page"]), r["name"].strip())
             for r in registered if r["date"] and r["page"]]
    newest = max((date for date, year, page, _ in bills if (year, page) in cited), default="")
    return [Amendment(citation=date, title=name) for date, year, page, name in sorted(bills)
            if date > newest and not any(y == year and page <= p <= page + OMNIBUS_SPAN for y, p in cited)]
