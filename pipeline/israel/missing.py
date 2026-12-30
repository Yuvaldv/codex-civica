#!/usr/bin/env python3
"""Pages for texts that the site knows of and does not have: what is missing, why, and what a reader can do.

  python pipeline/israel/missing.py            # laws, regulations and bylaws; run it after their own scripts
  python pipeline/israel/missing.py --fetch    # ask the Knesset again for the files of the laws

A page has `missing_text: true`; the site labels it and keeps it from search engines. When the text is found, the
page of the collection's own script takes its place. The treaties and extension orders whose files could not be read
are in `without-text.json` of their folder, each with the reason, as their own scripts write it.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
import urllib.parse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from common.frontmatter import quote, render_frontmatter, split_frontmatter  # noqa: E402
from israel import convert as laws, extension_orders, knesset, municipal, regulations, treaties  # noqa: E402
from israel.gazette import SEARCH, address, booklet_url  # noqa: E402

LAW_FILES = laws.ROOT / "data" / "missing" / "israel-laws.json"

# Addresses that these bodies publish themselves (2026-12-24).
GAZETTE_PAGE = "https://www.gov.il/he/departments/official_gazette"  # gives a telephone number and no email
KNESSET = ("הכנסת", "feedback@knesset.gov.il")  # its report under the Freedom of Information Law, 2025
OURS = "contact@justsocial.io"
INTERIOR = ("פניות הציבור, משרד הפנים", "pniotzibur@moin.gov.il")  # gov.il/he/departments/Units/1-dovrut

# Records whose wrong file was also downloaded from the ministry's own site, and when.
SEEN_AT_MINISTRY = {"13000": "30.12.2026", "13217": "30.12.2026"}

# Legislation that the source has and the converter refuses: Wikisource page id -> what is wrong there. None now.
REGULATIONS: dict[str, str] = {}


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


def page(front: list[str], title: str, gap: list[str], reasons: list[str], steps: list[tuple[str, str]], files: list[str], now: str = "") -> str:
    """`now`: a link that stands first. `steps`: what a reader can do, the most useful first, as (what, how)."""
    title = re.sub(r"([\\\[\]*_<>{}])", r"\\\1", title)
    section = lambda heading, lines: [f"## {heading}", "", *(f"- {line}" for line in lines), ""] if lines else []  # noqa: E731
    steps = [*steps, ("מצאתם את הנוסח?", f"שלחו אותו אלינו, ל-{link(OURS, 'mailto:' + OURS)}. נבדוק אותו ונוסיף אותו לאתר.")]
    return render_frontmatter([*front, "missing_text: true", "generated_by: pipeline/israel/missing.py"]) + "\n".join([
        f"# {title}", "", f"**הנוסח המלא עדיין חסר באתר.**{now}", "",
        *section("מה חסר", gap), *section("למה הוא חסר", reasons),
        *section("מה אפשר לעשות", [f"**{what}** {how}" for what, how in steps]), *section("קבצים רשמיים", files)])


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
    front += ["description: " + quote(f"{entry['name']}: הנוסח חסר באתר. למה הוא חסר, מה פורסם באופן רשמי ולמי אפשר לפנות."),
              f'source_url: "https://main.knesset.gov.il/apps/legislation/main/laws/{law_id}"']
    original = [p for p in publications if p["original"] and p["files"]]
    amendments = [p for p in publications if not p["original"]]
    knesset_page = f"https://main.knesset.gov.il/apps/legislation/main/laws/{law_id}"
    gap = ["הנוסח של החוק. במרשם הכנסת הוא רשום כתקף."]
    reasons = ["אין לו נוסח משולב בספר החוקים הפתוח, שממנו נלקחים הנוסחים המשולבים באתר."]
    if not original:
        old = min((p["date"] for p in publications if p["date"]), default="")
        first = next((line.split(": ")[1] for line in front if line.startswith("publication_date: ")), old)
        reasons.append("במאגר הכנסת אין קובץ של הנוסח המקורי." + (
            f" החוק הוא משנת {first[:4]}, לפני קום המדינה, ולכן לא פורסם במקור ברשומות של מדינת ישראל." if first and first < "1948-05-14" else ""))
    if amendments:
        reasons.append(f"יש קבצים רק של התיקונים לחוק ({len(amendments)}). כל אחד מהם פורסם בנפרד, ומהם לבדם אי אפשר להרכיב את הנוסח המלא.")
    steps = []
    if original:
        steps.append(("לקרוא את הפרסום המקורי.", "הקישור נמצא למטה. התיקונים המאוחרים אינם משולבים בו, ולכן צריך לקרוא גם אותם."))
    elif amendments:
        steps.append(("לקרוא את התיקונים.", "הקישורים נמצאים למטה. הם מראים מה שונה בחוק, אבל לא את כולו."))
    steps += [("לשאול את הכנסת.", f"אפשר לבקש ממאגר החקיקה את הנוסח או הפניה אליו: {link(KNESSET[1], 'mailto:' + KNESSET[1])}."),
              ("לשאול במחלקת רשומות.", gazette_office() + "."),
              ("לחפש בספרייה משפטית.", "בספריות של הפקולטות למשפטים יש קובצי חקיקה ישנים, שאינם תמיד ברשת."),
              ("לפני שמסתמכים על החוק:", "כדאי להתייעץ עם עורך או עורכת דין.")]
    files = [f"{link(p['name'], p['files'][0])} (הנוסח המקורי, PDF, {day(p['date'])})" for p in original]
    files.append(link("דף החוק באתר הכנסת, עם כל הפרסומים", knesset_page))
    files += [f"תיקון: {link(p['name'], p['files'][0]) if p['files'] else p['name']} ({day(p['date'])})" for p in amendments]
    return page(front, entry["name"], gap, reasons, steps, files)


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
        files.append(link(f"קובץ התקנות {register['booklet']}", address(3, int(register["booklet"]), year - 1, year + 1)))
    files = files or [link("חיפוש ברשומות, משרד המשפטים", SEARCH)]
    steps = [("לקרוא את הנוסח המשולב במקור.", f"הוא נמצא {link('בספר החוקים הפתוח', source)}, ואינו רשמי."),
             ("לבדוק בפרסום הרשמי.", "הקישורים נמצאים למטה. בכל חוברת יש רק מה שפורסם בה, בלי תיקונים מאוחרים."),
             ("לשאול במחלקת רשומות.", gazette_office() + ".")]
    return page(front, title, ["הנוסח של התקנות."], [reason], steps, files)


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
             "description: " + quote(f"{title}: הנוסח חסר באתר. למה הוא חסר, ואיך אפשר לבקש אותו מ{town} או ממשרד הפנים."),
             f"source_url: {quote(ministry)}", f"source_revised_at: {quote(row['תאריך עדכון'])}"]
    # The ministry's direct addresses of files do not open in a browser, even for files that are known to exist.
    archive = f"https://www.over.org.il/archive/{datasets[municipal.SUBJECTS + row['נושא']]}"
    record = f"{link('בארכיון "גרסאות לעם"', archive)}, ששומר עותק של המאגר (לאיתור, חפשו שם {row['מזהה מסמך']})"
    gap = ["הנוסח של חוק העזר. השם שבראש הדף הוא כפי שנרשם במאגר של משרד הפנים, ולא אומת."]
    wrong = reason.startswith(municipal.ANOTHER)
    if wrong:
        inside = " ".join(reason[len(municipal.ANOTHER):].strip(": ").split())
        reasons = [f"במאגר של משרד הפנים צורף לרשומה הזאת קובץ של חוק עזר אחר: {inside}.", f"את הקובץ השגוי אפשר לראות {record}."]
        reasons.append(f"הורדנו את הקובץ גם מהמאגר עצמו, ב-{SEEN_AT_MINISTRY[row['מזהה מסמך']]}, וגם שם הוא שגוי." if row["מזהה מסמך"] in SEEN_AT_MINISTRY
                       else "ראינו רק את העותק שבארכיון. ייתכן שבמאגר עצמו הקובץ כבר תוקן.")
    elif reason.startswith("no .docx"):
        # The archive's download of this subject stopped midway (84 files in a row), so the file itself may be sound.
        reasons = [f"הנוסחים כאן נלקחים מהעותק {record}, והקובץ של חוק העזר הזה חסר שם."]
    elif "<w:ins>" in reason:
        reasons = ["בקובץ של משרד הפנים נשארו תיקונים שלא אושרו או נדחו, ולא ברור מהו הנוסח הסופי.", f"אפשר לראות אותו {record}."]
    else:
        reasons = ["הקובץ של משרד הפנים אינו במבנה שאנחנו יודעים לקרוא באופן אמין, או שהוא סריקה.", f"אפשר לראות אותו {record}."]
    site, phone = home_page(authority.get("אתר אינטרנט")), (authority.get("טלפון") or "").strip()
    kind = {"עירייה": "עיריית", "מועצה מקומית": "המועצה המקומית", "מועצה אזורית": "המועצה האזורית"}
    contact = [f"{kind.get(authority['סוג גוף'], authority['סוג גוף'])} {town}"]
    if phone:
        contact.append(f"טלפון {phone}")
    if site:
        contact.append(link("אתר הרשות", site))
    steps = [("לבקש את הנוסח מהרשות המקומית.", f"זו הדרך הישירה ביותר, כי היא שקבעה את חוק העזר. בקשו נוסח מעודכן, ושאלו אם הוא עדיין בתוקף. "
              f"{', '.join(contact)} (הפרטים לפי מאגר משרד הפנים)."),
             ("לבדוק את הקובץ במאגר משרד הפנים.", f"{link(f'חוקי העזר בנושא {row["נושא"]}', ministry)}. לאיתור, חפשו שם את {town}."
              + (" ודאו ששם הרשות והנושא בתוך הקובץ נכונים." if wrong else ""))]
    if authority["מחוז"] == "יהודה ושומרון":
        reasons.append("חוקי עזר של רשויות ביהודה ושומרון אינם מתפרסמים בחוברות הרגילות של רשומות, ולכן אי אפשר להשלים אותו משם.")
    else:
        about = (re.search(r"\([^()]+\)", title) or [f"({row['נושא']})"])[0]
        search = f"{SEARCH}&FolderType=4&DocSummary={urllib.parse.quote(f'{town} {about}')}"
        steps.append(("לחפש את הפרסום ברשומות.", f"{link('החיפוש של משרד המשפטים', search)}. חוקי עזר מתפרסמים בחוברות \"חיקוקי שלטון מקומי\", "
                      "ובעבר ב\"קובץ התקנות\". בחוברת מופיע הנוסח שפורסם אז, בלי תיקונים מאוחרים."))
    steps.append(("לדווח למשרד הפנים.", f"{mail(INTERIOR)}. " + (
        f"אפשר לכתוב שברשומה {row['מזהה מסמך']} צורף קובץ של חוק עזר אחר, ולבקש את הקובץ הנכון." if wrong
        else f"אפשר לבקש את הקובץ של רשומה {row['מזהה מסמך']}.")))
    return page(front, title, gap, reasons, steps, [])


def missing_bylaws() -> dict[str, str]:
    rows = municipal.listed()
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
        if doc_id in here or doc_id in municipal.BY_NAME["listed_twice"] or municipal._key(row) in over:
            continue
        reason = municipal.convert_one((row, authorities[row["גוף מוניציפלי"]], None))[2]
        if reason and reason != "repealed" and key(row) not in known:
            known.add(key(row))
            out[doc_id] = bylaw_page(row, authorities[row["גוף מוניציפלי"]], reason, datasets)
    return out


# ─── Treaties and extension orders ──────────────────────────────────────────

# What `scanned.against` and the readers of files say -> what a reader is told.
WHY = [
    (r"([\d.]+)% of the words read with doubt", "המחשב לא היה בטוח בזיהוי של כ-{}% מהמילים. ברוב המקרים הסיבה היא סריקה דהויה, מטושטשת או מוכתמת."),
    (r"([\d.]+)% unknown words", "כ-{}% מהמילים שהתקבלו אינן מילים מוכרות בעברית, סימן לכך שהרבה מהן זוהו לא נכון."),
    (r"words of the other language", "העמוד מודפס בשתי שפות זו לצד זו, ובטקסט שהתקבל מילים בשפה האחרת התערבבו בתוך השורות בעברית."),
    (r"columns read as one", "העמוד מודפס בעמודות, ובזיהוי הן התערבבו זו בזו."),
    (r"read in the wrong order", "העמוד מודפס בעמודות, ובזיהוי הטקסט התקבל בסדר הלא נכון."),
    (r"a strip at the edge", "בשולי הסריקה יש פס טקסט, ולא היה אפשר לקבוע אם הוא חלק מהמסמך או מהעמוד הסמוך."),
    (r"letters that stand alone", "בטקסט שהתקבל יש אותיות בודדות מפוזרות, סימן לכך שמילים נשברו או שכתמים זוהו כאותיות."),
    (r"words cut at the end of a line", "מילים שנחתכו בסוף שורה לא התחברו להמשך שלהן, סימן לכך שחלק מהשורות נקטעו או התחלפו."),
    (r"articles without a number", "מספרים של כמה סעיפים לא זוהו, ולכן אי אפשר היה לסדר את הסעיפים בביטחון."),
    (r"jumps in the numbers", "מספרי הסעיפים שהתקבלו אינם רציפים, סימן לכך שסעיפים חסרים או שמספרים זוהו לא נכון."),
    (r"the end of the order", "בקובץ יש גם הודעות אחרות מאותה חוברת, ולא היה אפשר לקבוע היכן הצו מסתיים."),
    (r"mostly tables|columns without lines", "רוב הקובץ הוא טבלאות או רשימות. בזיהוי אוטומטי מספרים עלולים לעבור לשורה או לעמודה אחרת, וטעות כזו קשה לגלות."),
    (r"no Hebrew text", "בקובץ כמעט אין טקסט בעברית."),
    (r"a symbol without text", "בקובץ יש סימן מיוחד שלא הצלחנו לקרוא, והנוסח בלעדיו היה חסר."),
    (r"Hebrew text in the other column", "הקובץ ערוך בעמודות, וחלק מהטקסט בעברית נמצא בעמודה של השפה האחרת. לא היה אפשר לסדר אותו בביטחון."),
    (r"reads? differently", "קראנו את הקובץ בשתי תוכנות, והן לא הסכימו על הנוסח."),
]


def why(reason: str) -> str:
    for pattern, text in WHY:
        if m := re.search(pattern, reason):
            return text.format(*(f"{float(g):.0f}" if float(g) >= 1.95 else f"{float(g):.1f}" for g in m.groups()))
    raise ValueError(f"no words for the reason: {reason}")


def file_reasons(reason: str, files: int) -> list[str]:
    if reason.startswith("scan"):
        first = "הקובץ הרשמי הוא סריקה, כלומר תמונה של דפים מודפסים. קראנו אותו בזיהוי תווים אוטומטי, והתוצאה לא עברה את בדיקות האמינות שלנו."
    else:
        first = "הקובץ הרשמי לא עבר את בדיקות האמינות שלנו כשהמרנו אותו לטקסט."
    out = [first, why(reason)]
    if files > 1:
        out.append(f"המסמך מחולק ל-{files} קבצים. הבעיה היא ברובם או בקובץ הראשון, ולכן לא הצגנו רק חלק ממנו.")
    return [*out, "העדפנו לא להציג נוסח שעלולות להיות בו טעויות בלי שנדע היכן."]


def file_page(front: str, title: str, what: str, urls: list[str], reason: str, steps: list[tuple[str, str]], description: str) -> str:
    lines = [x for x in split_frontmatter(front)[0].strip().strip("-").strip().split("\n") if not x.startswith("generated_by")]
    lines.append("description: " + quote(description))
    kind = lambda url: "PDF" if url.lower().endswith(".pdf") else "Word"  # noqa: E731
    files = [f"{link('הקובץ המקורי' if len(urls) == 1 else f'הקובץ המקורי, חלק {n} מתוך {len(urls)}', url)} ({kind(url)}, gov.il)" for n, url in enumerate(urls, 1)]
    now = f" {link('לפתיחת הקובץ המקורי', urls[0])}." if len(urls) == 1 else " הקישורים לקבצים המקוריים נמצאים בתחתית הדף."
    return page(lines, title, [f"הנוסח של {what}. הקובץ הרשמי זמין לקריאה, ורק הטקסט שבו אינו מוצג כאן."],
                file_reasons(reason, len(urls)), [("לקרוא את הקובץ המקורי.", "הקישור אליו נמצא בתחילת הדף ובסופו." if len(urls) == 1 else "הקישורים לכל חלקי המסמך נמצאים בתחתית הדף."), *steps], files, now)


def treaty_page(t: dict) -> str:
    steps = [("לברר אם האמנה בתוקף, או לבקש עותק קריא יותר.", "אפשר לפנות למחלקה לאמנות במשרד החוץ."),
             ("לשאול במחלקת רשומות.", f"כתבי האמנה מתפרסמים ברשומות. {gazette_office()}.")]
    if t["party"]:
        steps.append(("לראות אמנות נוספות.", f"{link('אמנות עם אותו צד', '/treaties/israel?party=' + urllib.parse.quote(t['party']))}: {t['party']}."))
    return file_page(treaties.frontmatter(t), t["title"], "האמנה", t["files"], t["reason"], steps,
                     f"{treaties.shorter(t['title'])}: קישור לקובץ הרשמי של האמנה, והסבר למה הטקסט אינו מוצג באתר.")


def order_page(o: dict) -> str:
    subject = o["subjects"][0]
    steps = [("לחפש צו חדש יותר.", f"ייתכן שצו מאוחר תיקן או החליף את הצו הזה: {link('צווי ההרחבה באותו נושא', '/extension-orders/israel?category=' + urllib.parse.quote(subject))}."),
             ("לברר אם הצו בתוקף וחל עליכם.", "אפשר לשאול את משרד העבודה, ארגון עובדים, או עורך או עורכת דין לדיני עבודה."),
             ("לשאול במחלקת רשומות.", gazette_office() + ".")]
    return file_page(extension_orders.frontmatter(o, ""), o["title"], "צו ההרחבה", [o["url"]], o["reason"], steps,
                     f"{o['title']}: קישור לקובץ הרשמי של הצו, והסבר למה הטקסט אינו מוצג באתר.")


def write(folder: Path, pages: dict[str, str]) -> None:
    for old in folder.glob("*.md"):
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
    for folder, make in ((treaties.PAGES_DIR, treaty_page), (extension_orders.PAGES_DIR, order_page)):
        write(folder, {t["id"]: make(t) for t in json.loads((folder / "without-text.json").read_text(encoding="utf-8"))})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
