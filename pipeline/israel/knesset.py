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


# Classification -> category slug (site/scripts/countries/israel.js holds the labels).
CATEGORIES = {
    1: "citizenship", 3: "defense", 4: "public-security", 5: "housing-construction", 7: "health",
    9: "religion", 10: "environment", 11: "foreign-affairs", 12: "economic-arrangements",
    13: "basic-laws", 14: "education", 15: "agriculture", 16: "knesset", 18: "holidays",
    19: "taxation", 20: "commerce-industry", 21: "personal-status", 23: "real-estate",
    24: "civil-law", 25: "administrative-law", 26: "criminal-law", 27: "asset-management",
    28: "sports", 29: "maritime", 30: "judiciary", 33: "consumer-protection", 34: "immigration",
    35: "evidence-procedure", 36: "heads-of-state", 37: "welfare", 38: "local-authorities",
    41: "transportation", 42: "tourism", 44: "aviation", 45: "employment", 46: "budget",
    48: "communications", 50: "infrastructure",
    2: "elections", 6: "banking-finance", 17: "science", 22: "health-professions", 31: "development",
    32: "insurance-pensions", 39: "public-service", 40: "corporations", 43: "planning",
    49: "culture", 51: "state-loans", 52: "technology", 53: "emergency",
}
IN_FORCE = 6079
NOT_YET_IN_FORCE = 6083
# Still "in force" in the register, but over by their own text (checked 2026-12-23): last day, note.
ENDED = {
    2211363: ("2025-11-07", ""),  # section 4: at most 12 months of extensions, all used
    2212578: ("2025-11-18", ""),  # section 38
    2001379: ("2026-08-31", "הוראותיו ממשיכות לחול על מי שהחל לשרת לפני כן, עד תום שירותו."),
}


def laws_in_force() -> dict[str, dict]:
    """Register entry of every law in force or yet to come into force.

    The register calls a law in force from the day it is published, even when it starts
    later, so the start date is kept as well."""
    subjects, ministries = {}, {}
    for r in _all("KNS_IsraelLawClassificiation", "IsraelLawID gt 0"):
        subjects.setdefault(r["IsraelLawID"], []).append((r["ClassificiationID"], r["ClassificiationDesc"]))
    for r in _all("KNS_IsraelLawMinistry", "IsraelLawID gt 0"):
        ministries.setdefault(r["IsraelLawID"], []).append(r["GovMinistryID"])
    out = {}
    for law in _all("KNS_IsraelLaw", f"LawValidityID eq {IN_FORCE} or LawValidityID eq {NOT_YET_IN_FORCE}"):
        i = law["IsraelLawID"]
        if law["LawValidityID"] == NOT_YET_IN_FORCE and not law["ValidityStartDate"]:
            continue
        slugs = [CATEGORIES[n] for n, _ in subjects.get(i, []) if n in CATEGORIES]
        out[str(i)] = {
            "name": law["Name"].strip(), "validity": law["LawValidityDesc"],
            "published": (law["PublicationDate"] or "")[:10], "latest": (law["LatestPublicationDate"] or "")[:10],
            "starts": (law["ValidityStartDate"] or "")[:10], "starts_note": law["ValidityStartDateNotes"] or "",
            "ended": ENDED.get(i),
            "basic": bool(law["IsBasicLaw"]), "budget": bool(law["IsBudgetLaw"]),
            "category": "basic-laws" if law["IsBasicLaw"] else slugs[0] if slugs else "",
            "tags": [d for _, d in subjects.get(i, []) if d], "ministries": ministries.get(i, []),
        }
    return out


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


NOTHING_CITED = "2020-01-01"  # a text that cites no registered amendment: older ones only repealed what it already omits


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
    newest = max((date for date, year, page, _ in bills if (year, page) in cited), default=NOTHING_CITED)
    return [Amendment(citation=date, title=name) for date, year, page, name in sorted(bills)
            if date > newest and not any(y == year and page <= p <= page + OMNIBUS_SPAN for y, p in cited)]


ODATA_V4 = "https://knesset.gov.il/OdataV4/ParliamentInfo"  # the only one that lists regulations


REGULATIONS_SERIES = 370  # קובץ התקנות; the gazette's own search does not find the older booklets of the others


def booklet(row: dict) -> str:
    """The number of the gazette booklet that a regulation was published in."""
    number = row.get("MagazineNumber") or ""
    return number if row.get("PublicationSeriesID") == REGULATIONS_SERIES and number.isdigit() else ""


def secondary(numbers: list[str]) -> dict[str, dict]:
    """Register record of each regulation: publication day, enabling laws, whether it was repealed.

    The register has no "in force" field, and lists only some of the repeals."""
    def rows(entity: str, flt: str) -> list[dict]:
        out: list[dict] = []
        while True:
            page = get_json(f"{ODATA_V4}/{entity}", {"$filter": flt, "$orderby": "Id",
                                                     "$top": 100, "$skip": len(out)})["value"]
            out += page
            if len(page) < 100:
                return out

    def about(entity: str, key: str) -> list[dict]:
        return [r for i in range(0, len(numbers), 20)
                for r in rows(entity, " or ".join(f"{key} eq {n}" for n in numbers[i:i + 20]))]

    out = {str(r["Id"]): {"id": r["Id"], "published": (r["PublicationDate"] or "")[:10], "laws": [], "repealed": False,
                          "booklet": booklet(r)}
           for r in about("KNS_SecondaryLaw", "Id")}
    for r in about("KNS_SecLawAuthorizingLaw", "SecondaryLawID"):
        if (entry := out.get(str(r["SecondaryLawID"]))) and str(r["AuthorizingLawID"]) not in entry["laws"]:
            entry["laws"].append(str(r["AuthorizingLawID"]))
    for r in rows("KNS_SecToSecBinding", "BindingTypeDesc eq 'מבטל'"):  # a few hundred in all
        if entry := out.get(str(r["SecParentID"])):
            entry["repealed"] = True
    return out
