#!/usr/bin/env python3
"""Pages for texts that the site knows of and does not have: what is missing, the official file, and whom to ask.

  python pipeline/israel/missing.py            # laws, regulations and bylaws; run it after their own scripts
  python pipeline/israel/missing.py --fetch    # ask the Knesset again for the files of the laws

A page has `missing_text: true`; the site labels it and keeps it from search engines. When the text is found, the
page of the collection's own script takes its place. Scanned treaties and extension orders are listed with a link
to their file, without a page (`without-text.json`).
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from common.frontmatter import quote, render_frontmatter, split_frontmatter  # noqa: E402
from israel import convert as laws, knesset, municipal, regulations  # noqa: E402
from israel.gazette import SEARCH, booklet_url  # noqa: E402

LAW_FILES = laws.ROOT / "data" / "missing" / "israel-laws.json"

# Addresses that these bodies publish themselves (2026-12-24).
GAZETTE_PAGE = "https://www.gov.il/he/departments/official_gazette"  # gives a telephone number and no email
KNESSET = ("הכנסת", "feedback@knesset.gov.il")  # its report under the Freedom of Information Law, 2025
INTERIOR = ("פניות הציבור, משרד הפנים", "pniotzibur@moin.gov.il")  # gov.il/he/departments/Units/1-dovrut

# Legislation that the source has and the converter refuses: Wikisource page id -> what is wrong there.
_TABLE = "במקור יש טבלה ששורותיה אינן באותו אורך, ולא ברור איזה תא שייך לאיזו עמודה."
_LIST = "במקור יש טופס עם רשימה שהממיר שלנו עדיין אינו קורא."
REGULATIONS = {
    "358606": _TABLE, "317941": _TABLE, "1708594": _TABLE, "401565": _TABLE, "1705069": _LIST, "379996": _LIST,
    "335081": "במקור יש סימון שגוי של טקסט מחוק, ולא ברור מה בדיוק נמחק.",
    "460976": "במקור חסר ציון הפרסום הרשמי.",
}


def is_missing(page: Path) -> bool:
    return "\nmissing_text: true\n" in split_frontmatter(page.read_text(encoding="utf-8"))[0]


def link(text: str, url: str) -> str:
    text = re.sub(r"([\\\[\]*_<>{}])", r"\\\1", text)
    return f"[{text}]({url.replace('(', '%28').replace(')', '%29').replace(' ', '%20')})"


def mail(who: tuple[str, str]) -> str:
    return f"{who[0]}: {link(who[1], 'mailto:' + who[1])}"


def gazette_office() -> str:
    address = "reshumot_p@justice.gov.il"  # from a notice of 2013 on the ministry's old site
    return (f"{link('מחלקת רשומות, משרד המשפטים', GAZETTE_PAGE)}, טלפון 073-3926750, דוא\"ל "
            f"{link(address, 'mailto:' + address)} (המשרד פרסם את הכתובת ב-2013, ולא אימתנו שהיא עדיין פעילה)")


def page(front: list[str], title: str, gap: list[str], files: list[str], contacts: list[str]) -> str:
    title = re.sub(r"([\\\[\]*_<>{}])", r"\\\1", title)
    section = lambda heading, lines: [f"## {heading}", "", *lines, ""] if lines else []  # noqa: E731
    return render_frontmatter([*front, "missing_text: true", "generated_by: pipeline/israel/missing.py"]) + "\n".join([
        f"# {title}", "", "**הנוסח המלא עדיין חסר באתר.**", "",
        *section("מה חסר", [f"- {line}" for line in gap]),
        *section("המקור הרשמי", [f"- {line}" for line in files]),
        *section("למי אפשר לפנות", [f"- {line}" for line in contacts])])


# ─── Laws ───────────────────────────────────────────────────────────────────

def fetch_law_files(ids: list[str]) -> None:
    """The gazette files of each law and its amendments, as the Knesset lists them."""
    def ask(entity: str, flt: str) -> list[dict]:
        for wait in (5, 15, 30, 0):  # the server refuses many questions at once
            try:
                return knesset._all(entity, flt)
            except OSError:
                if not wait:
                    raise
                time.sleep(wait)
        return []

    found = {}
    for law_id in ids:
        bindings = ask("KNS_LawBinding", f"IsraelLawID eq {law_id}")
        original = {b["LawID"] for b in bindings if b["BindingType"] == knesset.ORIGINAL}
        bills = sorted({b["LawID"] for b in bindings})
        rows: list[dict] = []
        for i in range(0, len(bills), 15):
            which = " or ".join(f"BillID eq {n}" for n in bills[i:i + 15])
            files: dict[int, list[str]] = {}
            for d in ask("KNS_DocumentBill", which):
                if "פרסום ברשומות" in d["GroupTypeDesc"] and d["FilePath"].lower().endswith(".pdf"):
                    files.setdefault(d["BillID"], []).append(re.sub(r"(?<!:)//", "/", d["FilePath"]))
            rows += [{"name": b["Name"].strip(), "date": (b["PublicationDate"] or "")[:10],
                      "original": b["BillID"] in original, "files": files.get(b["BillID"], [])} for b in ask("KNS_Bill", which)]
        found[law_id] = sorted(rows, key=lambda r: r["date"])
        print(f"{law_id}: {len(rows)} publications")
    LAW_FILES.parent.mkdir(parents=True, exist_ok=True)
    LAW_FILES.write_text(json.dumps(found, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def missing_laws() -> list[str]:
    return sorted(i for i in laws.in_force() if not (p := laws.PAGES_DIR / f"{i}.md").exists() or is_missing(p))


def day(value: str) -> str:
    return ".".join(str(int(n)) for n in reversed(value.split("-")))


def law_page(law_id: str, publications: list[dict]) -> str:
    entry = laws.in_force()[law_id]
    front = laws.new_frontmatter(law_id).strip().strip("-").strip("\n").split("\n")
    front += ["description: " + quote(f"{entry['name']}: הנוסח חסר באתר. קישור לקבצים הרשמיים ופרטי קשר."),
              f'source_url: "https://main.knesset.gov.il/apps/legislation/main/laws/{law_id}"']
    original = [p for p in publications if p["original"] and p["files"]]
    amendments = [p for p in publications if not p["original"]]
    gap = ["החוק רשום בכנסת כתקף, אבל אין לו נוסח משולב במקור שממנו נלקחים חוקי האתר, ספר החוקים הפתוח."]
    if not original:
        gap.append("לנוסח המקורי לא נמצא קובץ במאגר הכנסת.")
    if amendments:
        gap.append(f"התיקונים לחוק ({len(amendments)}) פורסמו בנפרד, ואינם משולבים בנוסח אחד.")
    files = [f"{link(p['name'], p['files'][0])} (הנוסח המקורי, PDF, {day(p['date'])})" for p in original]
    files.append(link("דף החוק באתר הכנסת, עם כל הפרסומים", f"https://main.knesset.gov.il/apps/legislation/main/laws/{law_id}"))
    files += [f"תיקון: {link(p['name'], p['files'][0]) if p['files'] else p['name']} ({day(p['date'])})" for p in amendments]
    return page(front, entry["name"], gap, files, [f"{mail(KNESSET)} (מאגר החקיקה)", gazette_office()])


# ─── Regulations ────────────────────────────────────────────────────────────

def regulation_page(page_id: str, reason: str) -> str:
    record = json.loads((regulations.CACHE_DIR / f"{page_id}.json").read_text(encoding="utf-8"))
    name, content, register = record["page"]["title"], record["page"]["content"], record["register"] or {}
    title = re.sub(r"\s*\((?:תיקון|תיקונים):.*?\)$", "", re.search(r"<שם>\s*(.+)", content)[1]).strip()
    source = regulations.wikisource.page_url(name)
    front = [f"title_he: {quote(name)}", f"title: {quote(name)}", f"sidebar_label: {quote(name)}", "hide_table_of_contents: true",
             f"kind: {regulations.kind_of(name)}"]
    front += [f"{key}: {register[value]}" for key, value in (("register_id", "id"), ("publication_date", "published")) if register.get(value)]
    enabling = [i for i in register.get("laws", []) if (laws.PAGES_DIR / f"{i}.md").exists()]
    if category := next((c for i in enabling if (c := laws.field(laws.existing_frontmatter(i), "category"))), ""):
        front.append(f"category: {category}")
    if enabling:
        front += ["enabling_laws:", *(f'  - "{i}"' for i in enabling)]
    front += ["temporary: true"] * ("הוראת שעה" in title) + ["repealed: true"] * bool(register.get("repealed"))
    front += ["description: " + quote(f"{title}: הנוסח חסר באתר. קישור לפרסום הרשמי ופרטי קשר."), f"source_url: {quote(source)}"]

    files, series = [], 'ק"ת'
    for year, start, what, booklet in re.findall(r"\(\((?:ק\"ת )?(תש[^,\s]*), (\d+)\|([^|()]*(?:\([^()]*\)[^|()]*)*)\|(\d+)\)\)", content.split("\n@", 1)[0]):
        if url := booklet_url(f"{series} {year}", booklet):
            files.append(f"{link(f'קובץ התקנות {booklet}', url)}, {year}, עמוד {start}{' (תיקון)' if what.startswith('תיקון') else ''}")
    if not files and register.get("booklet") and register.get("published"):
        year = int(register["published"][:4])
        files.append(link(f"קובץ התקנות {register['booklet']}", f"{SEARCH}&FolderType=3&BookletNum={register['booklet']}"
                          f"&PublishDate_from={year - 1}-01-01&PublishDate_to={year + 1}-12-31"))
    files = files or [link("חיפוש ברשומות, משרד המשפטים", SEARCH)]
    gap = [reason, f"עד שנתקן, אפשר לקרוא את הנוסח המשולב {link('בספר החוקים הפתוח', source)} (לא רשמי)."]
    return page(front, title, gap, files, [gazette_office()])


# ─── Bylaws ─────────────────────────────────────────────────────────────────

# Sites of others that held an authority's page: their home page is not the authority's.
SHARED_SITES = {"www.golan.org.il", "www.rishonim.org.il", "www.negev-net.org.il", "www.romgalil.org.il",
                "muni.tik-tak.co.il", "www.myesha.org.il", "www.shimi.co.il"}


def home_page(address: str | None) -> str | None:
    """The home page of the authority's site. The ministry often lists an inner page, and many of these are gone."""
    m = re.match(r"(https?://)?([\w-]+(?:\.[\w-]+)+)(?=[/?#]|$)", (address or "").strip())
    return (m[1] or "http://") + m[2] if m and m[2] not in SHARED_SITES else None


def bylaw_page(row: dict, authority: dict, reason: str, datasets: dict[str, str]) -> str:
    title, town = " ".join(row["שם חוק"].split()), row["גוף מוניציפלי"]
    ministry = municipal.MINISTRY + row["מזהה נושא"]
    front = [f"title: {quote(title)}", "hide_table_of_contents: true", f"authority: {quote(town)}",
             f"authority_type: {quote(authority['סוג גוף'])}", f"district: {quote(authority['מחוז'])}", f"subject: {quote(row['נושא'])}",
             "description: " + quote(f"{title}: הנוסח חסר באתר. קישור למאגר משרד הפנים ופרטי קשר של {town}."),
             f"source_url: {quote(ministry)}", f"source_revised_at: {quote(row['תאריך עדכון'])}"]
    # The ministry's direct addresses of files do not open in a browser, even for files that are known to exist.
    archive = f"https://www.over.org.il/archive/{datasets[municipal.SUBJECTS + row['נושא']]}"
    files = [f"{link(f'חוקי העזר בנושא {row["נושא"]} במאגר משרד הפנים', ministry)}. לאיתור, חפשו שם את {town}",
             f"{link('הרשומה בארכיון "גרסאות לעם"', archive)}. לאיתור, חפשו שם {row['מזהה מסמך']}"]
    if reason == "the file holds another bylaw":
        gap = ["הקובץ שמשרד הפנים צירף לרשומה הזאת הוא של חוק עזר אחר, או שכותרתו שונה מהשם שברשימה."]
    elif reason.startswith("no .docx"):
        # The archive's download of this subject stopped midway (84 files in a row), so the file itself may be sound.
        gap = ["הטקסטים כאן נלקחים מהארכיון הציבורי \"גרסאות לעם\", ששומר עותק של מאגר משרד הפנים. "
               "הקובץ של חוק העזר הזה חסר בארכיון. אפשר לבקש אותו מהרשות."]
    elif "<w:ins>" in reason:
        gap = ["בקובץ נשארו תיקונים שלא אושרו או נדחו, ולא ברור מהו הנוסח הסופי."]
    else:
        gap = ["הקובץ אינו במבנה שהממיר שלנו קורא, או שהוא סריקה."]
    gap.append("השם כאן הוא כפי שנרשם במאגר, ולא אומת.")
    site, phone = home_page(authority.get("אתר אינטרנט")), (authority.get("טלפון") or "").strip()
    kind = {"עירייה": "עיריית", "מועצה מקומית": "המועצה המקומית", "מועצה אזורית": "המועצה האזורית"}
    contact = [f"{kind.get(authority['סוג גוף'], authority['סוג גוף'])} {town}"]
    if site:
        contact.append(link("אתר הרשות", site))
    if phone:
        contact.append(f"טלפון {phone}")
    return page(front, title, gap, files,
                [", ".join(contact) + " (לפי מאגר משרד הפנים)", mail(INTERIOR)])


def missing_bylaws() -> dict[str, str]:
    rows = json.loads((municipal.CACHE_DIR / "bylaws.json").read_text(encoding="utf-8"))
    bodies = json.loads((municipal.CACHE_DIR / "authorities.json").read_text(encoding="utf-8"))
    lists = municipal.CACHE_DIR / "datasets.json"
    datasets = json.loads(lists.read_text(encoding="utf-8")) if lists.exists() else municipal.list_datasets()
    authorities = {a["גוף מוניציפלי"]: a for a in bodies if a["קוד סוג ארגון"] == "4"}
    here = {p.stem for p in municipal.PAGES_DIR.glob("[0-9]*.md") if not is_missing(p)}
    key = lambda r: (r["גוף מוניציפלי"], municipal._letters(r["שם חוק"]))  # noqa: E731
    known = {key(r) for r in rows if r["מזהה מסמך"] in here}  # listed twice, and one of them is on the site
    over = municipal.repeals(rows)
    out = {}
    for row in sorted(rows, key=lambda r: r["תאריך עדכון"], reverse=True):
        doc_id = row["מזהה מסמך"]
        if doc_id in here or municipal._key(row) in over:
            continue
        reason = municipal.convert_one((row, authorities[row["גוף מוניציפלי"]], None))[2]
        if reason and reason != "repealed" and key(row) not in known:
            known.add(key(row))
            out[doc_id] = bylaw_page(row, authorities[row["גוף מוניציפלי"]], reason, datasets)
    return out


def write(folder: Path, pages: dict[str, str]) -> None:
    for old in folder.glob("[0-9]*.md"):
        if old.stem not in pages and is_missing(old):
            old.unlink()
    for i, text in pages.items():
        (folder / f"{i}.md").write_text(text, encoding="utf-8")
    print(f"{folder.parent.name}: {len(pages)} pages without a text")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--fetch", action="store_true", help="download the Knesset's list of files first")
    if parser.parse_args().fetch or not LAW_FILES.exists():
        fetch_law_files(missing_laws())
    files = json.loads(LAW_FILES.read_text(encoding="utf-8"))
    write(laws.PAGES_DIR, {i: law_page(i, files.get(i, [])) for i in missing_laws()})
    write(regulations.PAGES_DIR, {i: regulation_page(i, reason) for i, reason in REGULATIONS.items()
                                  if not (p := regulations.PAGES_DIR / f"{i}.md").exists() or is_missing(p)})
    write(municipal.PAGES_DIR, missing_bylaws())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
