#!/usr/bin/env python3
"""Extension orders (צווי הרחבה) -> extension-orders/israel/<name>.md

    python pipeline/israel/extension_orders.py --fetch     # download, then convert
    python pipeline/israel/extension_orders.py             # convert what was downloaded

The list and the files are the Ministry of Labor's, on gov.il, all of them PDF. Scans that are one order and
nothing else are read by Google Vision (`scan.py`, `scanned.py`), and their pages say so. The other files that cannot be
read with certainty are listed with a link to the official file and no text. Needs pdfplumber.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from common.frontmatter import quote, render_frontmatter  # noqa: E402
from common.law_markdown import render_body  # noqa: E402
from common.law_model import Law, Node, Run, Source  # noqa: E402
from israel.pdf_text import GAP, SUP, Line, Table, Unsupported, logical, read  # noqa: E402

from israel.web import USER_AGENT, get_json  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
PAGES_DIR = ROOT / "extension-orders" / "israel"
CACHE_DIR = ROOT / "data" / "raw" / "israel" / "extension-orders"
SITE = "https://www.gov.il"
TEMPLATE = "4b2a7c45-171d-4824-a698-b3b13a658134"  # the ministry's list of extension orders
SUBJECTS = {
    "emergency-hour": "מצב ביטחוני ושעת חירום", "industry-metal-electricity-electronics-software": "מתכת, חשמל ואלקטרוניקה",
    "recovery-payment": "דמי הבראה", "travel-expenses": "הוצאות נסיעה", "printing": "דפוס", "construction": "בנייה",
    "security": "שמירה ואבטחה", "import-and-export-trade": "יבוא, יצוא ומסחר", "moving": "הובלה והיסעים",
    "social-workers": "עובדים סוציאליים", "wood": "עץ", "diamonds": "יהלומים", "pension": "פנסיה", "cleaning": "ניקיון",
    "work-hours": "שעות עבודה", "plastica": "פלסטיקה", "agri": "חקלאות", "rubber": "גומי", "hotels": "מלונאות",
    "events-places": "אולמות וגני אירועים", "call-center-service-tour": "מוקד וסיור", "food-marketing-networks": "רשתות שיווק מזון",
    "cinema": "קולנוע", "craft-and-small-industry": "מלאכה ותעשייה זעירה", "tour-guides": "מורי דרך", "garages": "מוסכים",
    "personnel-services": "כוח אדם", "other": "אחר",
}
NOTES = "הערות שוליים"
LABELS = {"amended": "תיקונים", "signatures": "חתומים", "history": "פרסומים ותיקונים"}
_ORDER = re.compile(r"(?:תיקון (?:ל|טעות ב)?)?צ(?:ו|ווי) (?:ל?תיקון צו )?(?:ה)?הרחבה")
_MARK = re.compile(r"(\(?(?:\d{1,3}(?:\.\d{1,3})*\.?[א-ת]?|[א-ת]{1,2}|[א-ת]\d|\d+[א-ת])[.)]|[א-ת]\.\d+\.?|\d{1,2}(?:\.\d{1,2})+|[·•●])(?=\s|$)")


_PLAIN_HEADING = re.compile(r"(?:לפי חוק|ה?תוספת|ההוראות המורחבות|פרק|חלק|נספח)\b")


_SIGNED = re.compile(r"\(חמ|^שר|שר ה|___|\((?:\d{1,2} ב\w+ )?\d{4}\)$")


class Reader:
    """Turns the lines of one file into the text of its orders."""

    def __init__(self, pages: list[list], gazette: bool):
        self.items = [x for page in pages for x in page]
        self.gazette = gazette

    def cells(self, line: Line) -> list[str]:
        """The line cut at its wide gaps, from right to left."""
        return [plain(self._runs(part, [])).strip() for part in reversed(line.visual.split(GAP))]

    def text(self, line: Line) -> list[Run]:
        return self._runs(line.visual.replace(GAP, " "), line.sups)

    def _runs(self, visual: str, raised_text: list[str]) -> list[Run]:
        # A range is drawn "1-2" in some files and "2-1" in others; both mean from 1 to 2.
        visual = re.sub(r"(?<![\d./–-])(\d{1,3})-(\d{1,3})(?![\d./–-])",
                        lambda m: "-".join(sorted(m.groups(), key=int)), visual)
        text = re.sub(r"\](\d+)\[", r"[\1]", logical(visual))
        text = re.sub(r"([(\[]) +| +([)\],;:.])(?!\w)", r"\1\2", text)
        text = re.sub("(\\(חמ)[\u05b0-\u05bc]+", r"\1", text)  # stray points in the number of the file
        text = re.sub(r"\.{5,}", "…", text)
        if re.fullmatch(r"(?:\S ){2,}\S ?", text):  # a spaced-out heading
            text = text.replace(" ", "")
        runs, sups = [], iter(raised_text)
        for part in re.split(f"({SUP})", text):
            if part == SUP:
                raised = next(sups)
                number = re.sub(r"\D", "", raised)
                if not number:
                    runs.append(Run(raised))
                else:
                    runs.append(Run(number, kind="sup"))
                    if extra := re.sub(r"[\d()\[\]\s]", "", raised):
                        runs.append(Run(extra))
            elif part:
                runs.append(Run(part))
        return runs


def plain(runs: list[Run]) -> str:
    return "".join(r.text for r in runs)


def gather_tables(reader: Reader, items: list) -> list:
    """Tables drawn without lines: at least three rows in a row with the same number of short cells."""
    out, run = [], []

    def flush() -> None:
        if len(run) >= 3:
            out.append(Table(run[0].page, run[0].top, run[-1].bottom, 0, 0, [reader.cells(x) for x in run], []))
        else:
            out.extend(run)
        run.clear()

    for x in items:
        cells = reader.cells(x) if isinstance(x, Line) and x.gaps and not x.note and not x.sups else []
        fits = bool(cells) and not _MARK.match(cells[0]) and all(len(c) < 45 for c in cells)
        if run and (not fits or len(cells) != run[-1].gaps + 1 or x.page != run[-1].page):
            flush()
        (run if fits else out).append(x)
    flush()
    return out


def orders(reader: Reader) -> list[list]:
    """The lines of each order. In the gazette other notices stand before, after and between them."""
    if not reader.gazette:
        return [reader.items]
    found, current, signed, last = [], None, False, None
    for x in reader.items:
        if isinstance(x, Line) and not x.note:
            text = plain(reader.text(x))
            heading = x.bold and x.size > 9.7 and x.font.startswith("Hadasa")
            again = last is not None and last.page == x.page and 0 <= x.top - last.top < 16
            opens = x.bold and x.size > 9.5 and _ORDER.match(text) and not again
            if opens:
                current, signed = [], False
                found.append(current)
            elif heading and not again and (signed or text.startswith("הודעה")):
                current = None
            if heading or opens:
                last = x
            signed = signed or bool(re.search(r"\(\s*חמ\s", text))
        if current is not None:
            current.append(x)
    return found


def build(reader: Reader, items: list) -> list[Node]:
    nodes: list[Node] = []
    notes: list[Node] = []
    stack: list[tuple[float, Node]] = []
    last: Line | None = None
    signed = noting = False
    node = Node("table")  # the one being written
    lead = Counter(round(b.top - a.top, 1) for a, b in zip(items, items[1:])
                   if isinstance(a, Line) and isinstance(b, Line) and a.page == b.page and 0 < b.top - a.top < 30)
    lead_ = lead.most_common(1)[0][0] if lead else 12

    def centred(x: Line) -> bool:
        a, b = x.x0 - x.left, x.right - x.x1
        if not x.bold and x.x1 - x.x0 > (x.right - x.left) * 0.75:
            return False
        return min(a, b) > (x.right - x.left) * 0.05 and abs(a - b) < (x.right - x.left) * 0.06

    for x in gather_tables(reader, items):
        if isinstance(x, Table):
            nodes.append(Node("table", rows=[[cell_runs(reader, c) for c in row] for row in x.rows], spans=x.spans, header_rows=0))
            stack, last, node = [], None, nodes[-1]
            continue
        if x.gaps >= 2:
            raise Unsupported(f"page {x.page}: columns without lines: {plain(reader.text(x))[:60]}")
        runs = reader.text(x)
        text = plain(runs).strip()
        closing = bool(re.search(r"\(\s*חמ\s", text))
        signed = signed or closing
        noting = x.note or signed and not closing and (noting or bool(runs) and runs[0].kind == "sup")
        if noting:
            if notes and not (runs and next((r for r in runs if r.text.strip()), runs[0]).kind == "sup" or re.match(r"\[\d+\]", text)):
                notes[-1].runs += [Run(" "), *runs]
            else:
                notes.append(Node("paragraph", runs=runs))
            continue
        middle = centred(x)
        fits = last is not None and last.x0 - last.left > x.first_word + x.size * 0.6  # the word had room above
        far = last is not None and last.page == x.page and x.top - last.top > lead_ * 1.17 and x.top > last.top
        # A number at the head of a line that just goes on is not the number of a provision.
        mark = _MARK.match(text) if last is None or fits or far or x.x1 > last.x1 + 2 else None
        # The writer broke some long lines by hand, in the middle of a sentence.
        goes_on = (last is not None and nodes and node.kind == "paragraph" and not mark and x.top - last.top < x.size * 2.6 and not middle and not centred(last)
                   and not x.gaps and not last.gaps and not _SIGNED.search(text + plain(reader.text(last)))
                   and x.page == last.page and x.bold == last.bold and x.x1 <= last.x1 + 1
                   and last.x1 - last.x0 > (x.right - x.left) * 0.5
                   and re.search(r"[א-ת,–-]$", plain(reader.text(last)).strip()))
        if last is not None and nodes and nodes[-1].kind == "heading" and nodes[-1].level == 1 and middle and x.bold == last.bold \
                and x.size == last.size and x.page == last.page and x.top - last.top < x.size * 1.35 and not mark:
            nodes[-1].title += [Run(" "), *runs]
        elif goes_on:
            node.runs += [Run(" "), *runs]
        elif last is None or mark or middle != centred(last) or x.bold != last.bold and (fits or far) or (fits or far) \
                or x.x1 > last.x1 + x.size and not middle and len(nodes) and abs(x.x1 - x.right) > 3:
            node = Node("paragraph", runs=runs)
            short = (x.x1 - x.x0) < (x.right - x.left) * 0.75
            if x.bold and x.size > 9.7 and reader.gazette and not mark and x.font.startswith("Hadasa"):
                node = Node("heading", level=1, title=runs)
            elif middle and (x.bold or _PLAIN_HEADING.match(text)) and not mark and re.search(r"[א-ת]{2}", text):
                node = Node("heading", level=1, title=runs)
            elif x.bold and short and x.right - x.x1 < (x.right - x.left) * 0.35 and not re.search(r"[,;.]$", text) and not _MARK.match(text):
                node = Node("heading", level=2, title=runs)
            if node.kind == "heading":
                stack = []
                nodes.append(node)
            else:
                while stack and stack[-1][0] <= x.x1 + 5:
                    stack.pop()
                if mark and not (runs and runs[0].kind != "text"):
                    node.number = mark[1]
                    node.runs = [Run(runs[0].text.lstrip()[mark.end():].lstrip(), kind="text"), *runs[1:]]
                (stack[-1][1].children if stack else nodes).append(node)
                if mark:
                    stack.append((x.x1, node))
        else:
            into = nodes[-1].title if nodes[-1].kind == "heading" else node.runs
            into += [Run(" "), *runs]
        last = x
    if notes:
        nodes += [Node("heading", level=1, title=[Run(NOTES)]), *notes]
    return nodes


def cell_runs(reader: Reader, lines: list[Line] | str) -> list[Run]:
    if isinstance(lines, str):
        return [Run(lines)]
    out: list[Run] = []
    for i, line in enumerate(lines):
        out += ([Run(" ")] if i else []) + reader.text(line)
    return out


def convert_file(path: Path, title: str) -> str:
    made_with = subprocess.run(["pdfinfo", path], capture_output=True, text=True, check=True).stdout
    gazette = "Adobe PDF Library" in made_with  # a cutting from the official gazette
    reader = Reader(read(path, gazette), gazette)
    found = orders(reader)
    if not found:
        raise Unsupported("no order in the file")
    law = Law("x", "israel", "he", title, "as_enacted", Source("", "", "", "", "", ""))
    for items in found:
        law.body += build(reader, items)
    return render_body(law, LABELS, lambda run: None)


# ─── The check ──────────────────────────────────────────────────────────────

# Where the other program reads wrongly, compared by eye with the image of the page.
SEEN = {
    "extension-order-iron-swords4": {"חמ"},
    "extension-order-cinema-2004": {"ישתתפו", "יש"},
    "extension-order-diamonds-1997": {"כעמיתים"},
    "extention-order-recovery-recreation-2016": {"שבתוספת", "יחולו"},
    "expanding-rights-security-workers-22": {"לביניכם"},
    "extention-order-short-week-2018": {"43", "8", "182", "10", "1951", "30", "15", "2018"},
}


def differences(path: Path, body: str) -> list[str]:
    """Words and numbers that pdftotext, which reads the file in its own way, does not find in it."""
    other = subprocess.run(["pdftotext", path, "-"], capture_output=True, text=True, check=True).stdout
    other = re.sub("[\u0591-\u05bd\u05bf-\u05c7\u200e\u200f\u202a-\u202e\u2066-\u2069]", "", other)
    words, numbers = set(re.findall("[א-ת]+", other)), set(re.findall(r"\d+", other))
    page = body.split("\n", 1)[1].replace(NOTES, "").replace("**", " ").replace("&amp;", "&")
    page = re.sub(r"\\(.)", r"\1", re.sub(r"<sup>(.*?)</sup>|<br/>", r" \1 ", page))
    page = re.sub("[\u0591-\u05bd\u05bf-\u05c7]", "", page)
    seen = SEEN.get(path.stem, set())
    return ([w for w in re.findall("[א-ת]+", page) if w not in words | seen]
            + [n for n in re.findall(r"\d+", page) if n not in seen and not any(n in x for x in numbers)])


# ─── The site's files ───────────────────────────────────────────────────────

def fetch() -> None:
    (CACHE_DIR / "pdf").mkdir(parents=True, exist_ok=True)
    found: dict[str, dict] = {}
    while True:
        query = {"DynamicTemplateID": TEMPLATE, "QueryFilters": {"skip": {"Query": len(found)}}, "From": len(found)}
        answer = get_json(f"{SITE}/he/api/DynamicCollector", body=query)
        before = len(found)
        found |= {x["UrlName"]: x for x in answer["Results"]}
        if len(found) >= answer["TotalResults"] or len(found) == before:
            break
        time.sleep(1)
    (CACHE_DIR / "orders.json").write_text(json.dumps(list(found.values()), ensure_ascii=False), encoding="utf-8")
    for entry in found.values():
        path = CACHE_DIR / "pdf" / f"{entry['UrlName']}.pdf"
        if not path.exists():
            request = urllib.request.Request(address(entry), headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(request, timeout=120) as answer:
                path.write_bytes(answer.read())
            time.sleep(1)


def address(entry: dict) -> str:
    name = urllib.parse.quote(entry["Data"]["file_att"][0]["FileName"])
    return f"{SITE}/BlobFolder/dynamiccollectorresultitem/{entry['UrlName']}/he/{name}"


def describe(entry: dict) -> dict:
    listed = " ".join(entry["Data"]["title"].split())
    title = re.sub(r"\s*\(מבוטל\)", "", listed)
    title += ")" * (title.count("(") - title.count(")"))
    subject = entry["Data"].get("subject")
    subjects = [s.strip() for s in (subject if isinstance(subject, list) else [subject]) if s]
    year = re.search(r"(?:19|20)\d\d(?=\D*$)", title) or re.search(r"\d+\.\d+\.(\d\d)\b", title)
    return {
        "id": entry["UrlName"], "title": title,
        "year": (int(year[0]) if len(year[0]) == 4 else 2000 + int(year[1])) if year else None,
        "subjects": [SUBJECTS[s] for s in subjects] or [SUBJECTS["other"]],
        "repealed": title != listed and "מבוטל" in listed, "url": address(entry),
    }


def frontmatter(order: dict, body: str, recognised: bool = False) -> str:
    if not order["year"] and (signed := re.findall(r"\(\d{1,2} ב\w+ (\d{4})\)", body.split(NOTES)[0])):
        order = {**order, "year": int(signed[-1])}
    lines = [f"title: {quote(order['title'])}", "hide_table_of_contents: true"]
    if order["year"]:
        lines.append(f"year: {order['year']}")
    lines += ["subjects:", *(f"  - {quote(s)}" for s in order["subjects"])]
    if order["repealed"]:
        lines.append("repealed: true")
    lines += [f"source_name: {quote('משרד העבודה, gov.il')}", f"source_url: {quote(order['url'])}",
              *(["recognised: true"] if recognised else []), "generated_by: pipeline/israel/extension_orders.py"]
    return render_frontmatter(lines)


TYPED = PAGES_DIR.parents[1] / "data" / "missing" / "extension-orders"  # short ones that Vision could not read, typed from the image
_OPENS = re.compile(r"\W{0,3}(?:צו ?ה?רחבה|צו ל?תיקון צו הרחבה|תיקון (?:ל?צו|טעות))")
_ENACTS = re.compile("(?:בתוקף|לפי|מכוח) סמכות(?:י|ו|נו)")
_SIGNED = re.compile(r"\bשרת? (?:ה?עבודה|ה?כלכלה|ה?תעשי|ה?תעסוקה|ה?עבורה)|\bהשרה?\b\W*$")
_NOTICE = re.compile(r"\W{0,3}(?:הודעה|הודעת|אכרזה|מינוי|הסמכה|הסמכת|החלטה|אישור|הרשאה|היתר|תיקון טעות|צו )")


# Where the text stands in files that `find_order` cannot take apart, found by reading them: the number of the first paragraph
# and of the one after the last, how the first begins and how the last ends. If the numbers move, the nearest that fits is taken.
_PLACES = {
    "extension-order-human-resources-2004": (0, 159, "צו הרחבה בענף אספקת", "אהוד אולמרט שר התעשיה המסחר והתעסוקה"),
    "extension-order-transport-2007": (0, 91, "צו הרחבה בענף ההובלה", "אליהו ישי שר התעשיה המסחר והתעסוקה"),
    "extention-order-agriculture-2001": (9, 382, "צו הרחבה בענף החקלאות", "טבלה"),
    "extention-order-agriculture-administrative-2000": (7, 315, "צו הרחבה בענף החקלאות", "רענן כהן שר העבודה והרווחה"),
    "extension-order-restaurant": (7, 141, "צו הרחבה להסכם הקיבוצי ב", "טבלה"),
    "wage-update1426": (0, 47, 'היחידה ליחסי עבודה', 'משפטי, לשכה משפטית'),
    "salary-update26": (0, 38, "24 דצמבר 2025 ד' טבת תשפ", 'שפטית, משרד העבודה'),
    "social-workers-2025": (7, 142, 'צו הרחבה לעובדים סוציאלי', 'ריב לוין שר העבודה'),
    "extension-order-12159-part2": (6, 115, 'לפי חוק הסכמים קיבוציים,', 'ב בן צור שר העבודה'),
    "extension-order-social-workers-12121": (4, 329, 'צו הרחבה לעובדים סוציאלי', 'דפס במדפיס הממשלתי'),
    "extension-order-2022-10874": (4, 620, 'צו הרחבה לעובדים סוציאלי', 'במדפיס הממשלתי'),
    "yalkot-10412": (4, 43, 'צו הרחבה בענף השמירה והא', 'אורנה ברביבאי'),
    "extension-order-cleaning-correction": (0, 21, 'הסכם עבודה קיבוצי כללי (', '"ד 40033 ת"א 61400'),
    "extension-order-metal-electricity-youth-1975": (10, 24, 'חוק הסכמים קיבוציים, תשי', 'טבלה'),
    "extension-order-metal-electricity-1979": (3, 41, 'צו הרחבה בענף המתכת, החש', ' שר העבודה והרווחה'),
    "extension-order-metal-electricity-correction1985": (16, 37, 'תיקונים לצווי הרחבה', ' שר העבודה והרווחה'),
    "framework-agreement-2000": (6, 36, 'צו הרחבה - הסכם מסגרת 20', 'שר העבודה והרווחה'),
    "extention-order-recovery-2010": (3, 12, 'בתוקף סמכותי לפי סעיף 25', 'ייה המסחר והתעסוקה'),
    "extention-order-recovery-2012": (0, 14, 'משרד התמ"ת השר צו הרחבה ', '. התשס"ח, עמ\' 4494'),
    "extension-order-wood-1973": (9, 45, 'חוק הסכמים קיבוציים, תשי', 'ף אלמוגי שר העבירה'),
    "extension-order-wood-1979": (5, 84, 'צו הרחבה בענף העץ לפי חו', 'טבלה'),
    "extension-order-wood-1985": (7, 173, 'צו הרחבה בענף העץ לפי חו', ' שר העבודה והרווחה'),
    "extension-order-craft-1980": (5, 50, 'צו הרחבה בענפי המלאכה וה', '"פ תש"ם, עמ\' 1133.'),
    "extension-order-printing-1973": (43, 70, 'חוק הסכמים קיבוציים, תשי', 'אלמוגי i שר העבודה'),
    "extension-order-printing-june-1975": (4, 14, 'צו הרחבה בענף דפוס - בלט', '"פ תשל"ד, עמ\' 517.'),
    "extension-order-printing-dec-1975": (61, 91, 'תיקון צו הרחבה בענף דפוס', 'משה ברעם שר העבודה'),
    "extension-order-printing-1979": (77, 130, "צו הרחבה בענף הדפוס (עת", "חנן 3-107"),
    "extension-order-printing-1985": (143, 362, 'צו הרחבה בענף הדפוס לפי ', ' שר העבודה והרווחה'),
    "extension-order-printing-1986": (6, 110, 'תיקונים לצווי הרחבה בענף', ' שר העבודה והרווחה'),
    "extension-order-import-export-1982-addition": (10, 35, 'צו הרחבה', ' שר העבודה והרווחה'),
    "extension-order-import-export-1983": (13, 33, 'צו הרחבה לפי חוק הסכמים ', ' שר העבודה והרווחה'),
    "extension-order-import-export-1992-correction": (40, 45, 'תיקון טעות בצו הרחבה בענ', '"ח התשי"ז, עמ\' 63.'),
    "extension-order-construction-2010": (6, 238, '4290. צו הרחבה בענף הבני', 'ייה המסחר והתעסוקה'),
}


def place(items: list, name: str) -> tuple[int, int]:
    i, j, begins, ends = _PLACES[name]
    text = [" ".join(p.text.split()) for p in items]
    first = min((n for n, t in enumerate(text) if t.startswith(begins)), key=lambda n: abs(n - i), default=None)
    last = min((n for n, t in enumerate(text) if t.endswith(ends)), key=lambda n: abs(n - j + 1), default=None)
    if first is None or last is None or last < first:
        raise Unsupported("the text is not at its place in the file")
    return first, last + 1


def find_order(items: list, title: str) -> tuple[int, int]:
    """Where the order of this name stands among the paragraphs of a file: the first, and the one after the last. In a
    cutting from the gazette it ends with the name of the minister."""
    text = [" ".join(p.text.split()) for p in items]
    starts = [i for i, t in enumerate(text) if _ENACTS.search(t) and ("קיבוציים" in t or "מצווה" in t)]
    if not starts:
        raise Unsupported("no order found")
    names = {w for w in re.findall("[א-ת]{4,}", title) if w not in {"הרחבה", "בענף", "לעובדים", "בדבר", "נובמבר", "דצמבר", "נוסח", "משולב"}}
    found = []
    for s in starts:
        first = s
        while first > max(0, s - 5) and not _OPENS.match(text[first]):
            first -= 1
        if not _OPENS.match(text[first]):
            first = s
        about = " ".join(text[first:s + 1])
        found.append((sum(w[-4:] in about or w[:4] in about for w in names), -first, first, s))
    best = max(found)
    if sum(f[0] == best[0] for f in found) > 1 and "ילקוט" in " ".join(text[:4]):
        raise Unsupported("several orders of this name in the file")
    if best[0] * 2 < len(names):
        raise Unsupported("the order in the file has another name")
    first, enacts = best[2], best[3]
    if not any("הפרסומים" in t or "ילקוט" in t for t in text[:30]):
        return first, len(items)
    for end in range(enacts + 1, len(items)):
        if _SIGNED.search(text[end][-60:]) and len(text[end]) < 140:
            return first, end + 1
        if items[end].centred and _NOTICE.match(text[end]):
            raise Unsupported("another notice begins before the order is signed")
    raise Unsupported("the end of the order was not found")


def convert_scan(order: dict) -> tuple[str, str]:
    """From what Google Vision read (`scan.py`)."""
    from israel import scanned, treaties  # they use this module

    if (path := TYPED / f"{order['id']}.md").exists():
        body = f"# {order['title']}\n\n{path.read_text(encoding='utf-8')}"
        return frontmatter(order, body, recognised=True) + body, ""
    if not (pages := scanned.read("extension-orders", order["id"])):
        return "", "scan"
    law = Law("x", "israel", "he", order["title"], "as_enacted", Source("", "", "", "", "", ""))

    def render(items: list) -> str:
        law.body = treaties.build([treaties.split_mark(p) for p in items])
        return render_body(law, LABELS, lambda run: run.url)

    def cut(items: list) -> tuple[int, int]:
        return place(items, order["id"]) if order["id"] in _PLACES else find_order(items, order["title"])

    try:
        body = scanned.body_of(pages, treaties.Para, render, order["url"], cut, tables=True)
    except Unsupported as e:
        return "", f"scan: {e}"
    return frontmatter(order, body, recognised=True) + body, ""


_FOOT_LINE = re.compile(
    r"""- (?:\d{3,5} )?ילקוט הפרסומים \d{4,5}, [א-ל]{1,2}["'׳״]?[א-ל]? ב(?:אדר [אב]'|[א-ת]{2,6})(?: ה?תש[א-ת"״]{2,5}, \d{1,2}[.,]\d{1,2}[.,]\d{4}(?: (?:[a-z]{3} )?\d{3,5}(?= |$))?|(?= |$))"""
    r"""|- (?:המחיר [\d.]+ שקלים(?: חדשים)? )?ISSN 0334-3030 סודר .*""")


def without_feet(page: str) -> str:
    """Without the feet of the booklet's pages that were read as paragraphs. A sentence that one of them cut goes on."""
    out: list[str] = []
    for line in page.split("\n"):
        if not (m := _FOOT_LINE.match(line)):
            out.append(line)
            continue
        while out and not out[-1].strip():
            out.pop()
        if rest := line[m.end():].strip():
            if out and re.search(r"[א-ת,]$", out[-1]) and not out[-1].startswith(("#", ">")):
                out[-1] += f" {rest}"
            else:
                out += ["", f"- {rest}"]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(out)).replace("(לא הורחב(", "(לא הורחב)")


def convert_one(order: dict) -> tuple[str, str]:
    page, reason = _convert_one(order)
    return without_feet(page), reason


def _convert_one(order: dict) -> tuple[str, str]:
    """(page, reason there is none). Of a file whose own text cannot be used, what Vision read may be."""
    page, reason = convert_text(order)
    if not page and not reason.startswith(("scan", "not an order")):
        page, seen = convert_scan(order)
        reason = "" if page else f"{reason}; {seen}"
    return page, reason


_JUMBLED = {"extension-order-rubber-1977"}  # looked at: its columns were read in the wrong order


def convert_text(order: dict) -> tuple[str, str]:
    if order["id"] in _JUMBLED:
        return "", "scan: read in the wrong order"
    path = CACHE_DIR / "pdf" / f"{order['id']}.pdf"
    fonts = subprocess.run(["pdffonts", path], capture_output=True, text=True).stdout.splitlines()[2:]
    images = subprocess.run(["pdfimages", "-list", path], capture_output=True, text=True).stdout.splitlines()[2:]
    if not fonts or any(int(x.split()[3]) > 1000 and int(x.split()[4]) > 1000 for x in images):
        return convert_scan(order)
    if "צו" not in order["title"]:
        return "", "not an order"
    try:
        body = convert_file(path, order["title"])
    except Unsupported as e:
        return "", str(e)
    if found := differences(path, body):
        return "", f"read differently by pdftotext: {' '.join(found[:8])}"
    return frontmatter(order, body) + body, ""


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--fetch", action="store_true", help="download first (about 150 files)")
    parser.add_argument("--dry-run", action="store_true", help="convert and check, write nothing")
    args = parser.parse_args()
    if args.fetch:
        fetch()
    listed = [describe(e) for e in json.loads((CACHE_DIR / "orders.json").read_text(encoding="utf-8"))]
    from israel import scanned
    scanned.vocabulary()  # once, for all the processes
    with ProcessPoolExecutor(mp_context=get_context("fork")) as pool:
        results = list(pool.map(convert_one, listed))
    pages = {o["id"]: page for o, (page, _) in zip(listed, results) if page}
    named = {re.sub(r"\W", "", o["title"]) for o in listed if o["id"] in pages}
    others = [{**o, "reason": reason} for o, (_, reason) in zip(listed, results) if o["id"] not in pages and re.sub(r"\W", "", o["title"]) not in named]
    if not args.dry_run:
        PAGES_DIR.mkdir(parents=True, exist_ok=True)
        for old in PAGES_DIR.glob("*.md"):
            if old.stem not in {"index", "page", *pages}:
                old.unlink()
        for i, page in pages.items():
            (PAGES_DIR / f"{i}.md").write_text(page, encoding="utf-8")
        (PAGES_DIR / "without-text.json").write_text(
            json.dumps(others, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    for order, (_, reason) in zip(listed, results):
        if reason and not reason.startswith("scan"):
            print(f"FAIL  {order['id']}  {order['title']}\n        {reason}")
    print(f"{len(listed)} listed, {len(pages)} converted, {sum(chr(10) + scanned.MARK in p[:3000] for p in pages.values())} of them from scans, "
          f"{len(others)} with a link only")
    for reason, n in Counter(re.sub(r"[\d.]+%?", "…", r) for _, r in results if r.startswith("scan")).most_common():
        print(f"  {n:5} {reason}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
