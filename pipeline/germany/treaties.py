#!/usr/bin/env python3
"""International treaties from Bundesgesetzblatt Teil II -> Markdown. Needs pdfplumber and pdftotext.

  python pipeline/germany/fetch_treaties.py --index            first: what there is
  python pipeline/germany/treaties.py --list                   which entries hold a treaty, and in which issues
  python pipeline/germany/treaties.py [--year 2015] [--id bgbl2-2015-35-2] [--dry-run]

Only issues with digital text (since 1999). Older ones are scans: see pipeline/germany/VISION.md. The text is the one
published on that day; later changes and terminations are not in it. If the gazette prints the treaty in several
languages side by side, the page has the German wording and says which others the original holds.
"""
from __future__ import annotations

import argparse
import difflib
import datetime
import functools
import json
import re
import sys
import unicodedata
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import pdfplumber

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "pipeline"))

from common.frontmatter import render_frontmatter  # noqa: E402
from common.law_markdown import render_body  # noqa: E402
from common.law_model import Law, Source  # noqa: E402
from germany import signs  # noqa: E402
from germany import archive, check  # noqa: E402
from germany.fetch_treaties import RAW  # noqa: E402
from germany.gazette_pdf import Line, Reader, wrap  # noqa: E402
from germany.orders import letters, pdf_text  # noqa: E402

OUT = ROOT / "treaties/germany"
FIRST_DIGITAL = 1999
FRAME = re.compile(r"(?:\d+\s*)?Bundesgesetzblatt\s?,?\s?Jahrgang\s?\d{4},?\s?Teil\s?II?,?\s?Nr\.|Seite \d+ von \d+|Bundesgesetzblatt$|Teil II?$|\d{4}\s+Ausgegeben zu|\d{4}$|Nr\. ?\d+$|Das Bundesgesetzblatt im Internet")
TREATY = r"(?:[Aa]bkommen|[Üü]bereinkommen|[Üü]bereinkunft|[Vv]ertrag|[Vv]ereinbarung|[Pp]rotokoll|[Kk]onvention|[Nn]otenwechsel|[Cc]harta|[Ss]atzung|[Aa]bmachung|[Rr]egierungsabkommen|[Vv]erwaltungsabkommen|[Aa]kte|[Aa]bsprache|[Ss]tatut|[Rr]egelung)"
# Notices about the state of a treaty: who has joined, when it starts or ends. They do not hold its text.
STATE = re.compile(r"Geltungsbereich|Inkrafttreten|Außerkrafttreten|Kündigung|Wiederanwendung|Weiteranwendung|Weitergeltung|Rechtsnachfolge|Berichtigung|Ausdehnung|Erlöschen|Suspendierung|Beendigung|Beitritt\b.*?\bzu[mr]?\b(?!.*Gesetz)")

SCRAMBLED = re.compile("[\u0590-\u08ff\u0900-\u0dff\u0e00-\u0eff\u1000-\u109f\u1780-\u17ff]")


def kind_of(title: str) -> str | None:
    """What the entry is, by its title; None if it holds no treaty."""
    if re.match(r"(?:\w+ )?(?:Gesetz|Vertragsgesetz)\b", title) and re.search(TREATY, title):
        return "Vertragsgesetz"
    if STATE.search(title.split(" (")[0]):
        return None
    if re.match(r"(?:\w+ )?Verordnung (?:zu|über) ", title) and re.search(TREATY, title):
        return "Verordnung zu einem Vertrag"
    if re.match(r"Bekanntmachung (?:der|des|von) ", title) and re.search(TREATY, title):
        return "Bekanntmachung eines Vertrags"
    return None


def subject(title: str) -> str:
    """The kind of agreement in the words of its title."""
    m = re.search(TREATY, title)
    return m[0][0].upper() + m[0][1:] if m else "Sonstiges"


CONTENTS = {(1995, 15): 1, (1995, 17): 2}  # issues whose list of contents fills two pages, and how many pages the index is wrong for that


# Some PDFs store the letters of Slavic and Baltic names under the number of another sign: "Hodo‰" for "Hodoš". Both readings
# have the same number, so that comparing them shows nothing.
WRONG_LETTERS = re.compile(r"\b\w*[^\W\d_]‰\w*|\b\w*[a-z][∏∂∆Ï¥¿ÇÊ‚‡](?=[a-zà])\w*|\b[âÎÏ][a-z]+(?:sk|ch|kov|[íãá])\w*"
                           r"|\b\w*[a-z](?:ã(?![oe])|∏|ﬁí)\w*")
DOUBLED = re.compile(r"\b\w*([^\W\d_])\1([^\W\d_])\2([^\W\d_])\3([^\W\d_])\4\w*")


def scrambled(body: str) -> list[str]:
    """Words mixed from two lines ("zwischeznwdisecrhReengdieerruBng"), or with every letter twice."""
    text = re.sub(r"<[^>]+>|https?://\S+|www\.\S+", " ", body)
    return [m[0] for m in DOUBLED.finditer(text) if len(set(m[0].lower())) > 3] + \
           [w for w in re.findall(r"[^\W\d_]{20,}", text) if len(re.findall(r"[a-zäöüß][A-ZÄÖÜ][a-zäöüß]", w)) > 1]


# The yearly contents list of 1999 stands in the middle of this PDF: (its first page, how many pages).
INSERTED = {(2000, 2): (11, 44)}


def moved(issue: list[dict], path: Path) -> None:
    """The index counts the pages of some issues from the second entry on, so that the first one stands on a page below 1.

    It stands on page 2, like everywhere. This is put right only if all entries are inside the PDF then."""
    known = [x for x in issue if x["page"] and x["pdf_page"] is not None]
    least = min((x["pdf_page"] for x in known), default=0)
    if least < 0 and path.exists() and max(x["pdf_page"] for x in known) + 2 - least <= pages(path):
        for x in known:
            x["pdf_page"] += 2 - least


def entries() -> tuple[list[dict], dict[tuple[int, int], list[dict]]]:
    items = json.loads(signs((RAW / "index.json").read_text(encoding="utf-8")))
    issues: dict[tuple[int, int], list[dict]] = {}
    items = [x for x in items if x["id"] not in ("bgbl2-1990-35-1", "bgbl2-2002-29-0")]  # the index has them twice
    for x in items:
        x["title"] = re.sub(r" -- \d+ MB-Version .*--$", "", " ".join((x["title"] or "").split()))  # a remark of the index
        issues.setdefault((x["year"], x["number"]), []).append(x)
    for (year, number), found in issues.items():
        moved(found, RAW / f"bgbl2_{year}_{number}.pdf")
        for x in found:
            x["pdf_page"] = (x["pdf_page"] or 0) + CONTENTS.get((year, number), 0)
            at, more = INSERTED.get((year, number), (0, 0))
            x["pdf_page"] += more if x["pdf_page"] >= at else 0
        found.sort(key=lambda x: (x["pdf_page"] or 0, int(x["id"].rsplit("-", 1)[1])))
    return [x for x in items if x["year"] >= FIRST_DIGITAL and x["pdf_page"] and kind_of(x["title"])], issues


def plain(text: str) -> str:
    text = re.sub("[ﬀﬁﬂﬃﬄ]", lambda m: unicodedata.normalize("NFKC", m[0]), text)
    return re.sub(r"[^a-zäöüß0-9]", "", text.lower()).translate({ord("l"): "i", ord("1"): "i"})  # "Anlage l" in the index


ADVERT = re.compile(r"Format DIN A ?4|Einzelstücke können zum Preis|Einbanddecke|Voreinsendung des Betrages")


def placed(items: list, entry: dict, issue: list[dict], page: int) -> int | None:
    """Where an entry begins whose title differs in the index: the third notice of the index on this page is the third on the page.

    Only if the index and the page have the same number of them."""
    here = [x["id"] for x in issue if x["pdf_page"] == page]
    starts = [i for i, x in enumerate(items) if isinstance(x, Line) and x.leaf == page and x.sheet and (x.centre or x.bold)
              and re.match(r"(?!Diese )(?:\w+ )?(?:Bekanntmachung|Gesetz|Verordnung|Berichtigung)\b", x.text.strip()) and len(x.text) < 90
              and not (i and isinstance(items[i - 1], Line) and items[i - 1].leaf == page and x.top - items[i - 1].top < 1.5 * x.size)]
    return starts[here.index(entry["id"])] if entry["id"] in here and len(starts) == len(here) else None


def lines_apart(items: list, whole: str) -> tuple[list[Line], list[Line]]:
    """The lines that are long enough to say something, and those of them that the other reading does not have in one piece."""
    lines = [x for x in items if isinstance(x, Line) and len(plain(x.text)) > 12 and not x.wide_gap]
    return lines, [x for x in lines if plain(x.text) not in whole and plain(re.sub(r"^\s*[\d.]+\s", "", x.text)) not in whole]


def order(items: list, raw: str, few: float = 0.04) -> list[str]:
    """Every line must stand in one piece in the second reading too: two columns read as one line would not."""
    whole = plain(raw)
    lines, apart = lines_apart(items, whole)
    # One page whose columns are mixed must not hide among the hundreds of a long treaty.
    each, wrong = Counter(x.leaf for x in lines), Counter(x.leaf for x in apart)
    if bad := [n for n in wrong if wrong[n] > max(5, 0.15 * each[n])]:
        return [f"page {n} of the PDF: {wrong[n]} of {each[n]} lines stand otherwise in the second reading: “{next(x.text for x in apart if x.leaf == n)[:70]}”" for n in bad[:5]]
    apart = [x.text for x in apart]
    # In tables every word must be one there: lines that are no table's cut words in two.
    known = set(re.findall(r"[^\W\d_]+", raw))
    words = [w for x in items if not isinstance(x, Line) for w in re.findall(r"[^\W\d_]{3,}", _text(x))]
    cut = [w for w in words if w not in known and (len(w) < 9 or plain(w) not in whole)]
    if len(cut) > max(5, 0.06 * len(words)):
        return [f"{len(cut)} of {len(words)} words in tables are cut: {cut[:6]}"]
    return [f"{len(apart)} of {len(lines)} lines stand otherwise in the second reading: “{apart[0][:70]}”"] if len(apart) > max(3, few * len(lines)) else []


@functools.lru_cache(None)
def pages(path: Path) -> int:
    with pdfplumber.open(path) as pdf:
        return len(pdf.pages)


def find(items: list, title: str, start: int = 0) -> int | None:
    """The line with which an entry begins: the letters of its title follow from there."""
    want = plain(title.split(" (")[0])[:60]
    lines = [plain(x.text) if isinstance(x, Line) else "" for x in items]
    for i in range(start, len(items)):
        if lines[i] and (want.startswith(lines[i][:60]) or lines[i].startswith(want)):
            run = ""
            for x in lines[i:i + 12]:
                run += x
                if len(run) >= len(want):
                    break
            if run.startswith(want):
                return i
    # A slip in the index ("Vereibarung"): the one place where nearly all letters agree.
    near = [i for i in range(start, len(items)) if lines[i] and want.startswith(lines[i][:8])
            and difflib.SequenceMatcher(None, "".join(lines[i:i + 8])[:len(want)], want, autojunk=False).ratio() > 0.93]
    return near[0] if len(near) == 1 else None


def compared(reader: Reader, raw: str) -> list[str]:
    """Every letter of the pages against the second reading."""
    whole = letters("".join(_text(x) for x in reader.items) + "".join(reader.dropped))
    printed = letters(raw)
    for sign in "ﬀﬁﬂﬃﬄ":  # joined letters: some versions of pdftotext write them as two or three
        for counted in (whole, printed):
            if n := counted.pop(sign, 0):
                counted.update({x: n * k for x, k in Counter(unicodedata.normalize("NFKC", sign)).items()})
    for sign in "´¸˝˘¨ˇ˙˚˛˜¯":  # an accent that stands alone: some versions write the sign that joins the letter before it
        for counted in (whole, printed):
            if n := counted.pop(sign, 0):
                counted["\u030c" if sign == "ˇ" else unicodedata.normalize("NFKD", sign).strip()] += n
    if "\ufffd" in whole:  # letters that the PDF does not name, as a rule in the other language
        common = re.compile(r"[A-Za-z0-9ÄÖÜäöüß§]")
        whole, printed = (Counter({k: n for k, n in c.items() if common.match(k)}) for c in (whole, printed))
    if not printed - whole and set(whole - printed) <= {"€", "„"} and whole != printed:  # pdftotext leaves these signs out in some fonts
        printed = whole
    if whole != printed:
        return [f"letters lost {dict((printed - whole).most_common(8))}, added {dict((whole - printed).most_common(8))}"]
    return []


def renumbered(issue: list[dict], length: int) -> list[dict]:
    """The index has the printed page number of some entries instead of that of the PDF."""
    steps = Counter(x["page"] - x["pdf_page"] for x in issue if x["page"] and 0 < (x["pdf_page"] or 0) <= length)
    steps = steps or Counter([min(x["page"] for x in issue if x["page"]) - 2] if any(x["page"] for x in issue) else [0])  # the first entry stands on the second page
    step = steps.most_common(1)[0][0]
    issue = [{**x, "pdf_page": x["page"] - step if x["page"] else 0} if (x["pdf_page"] or 0) > length else x for x in issue]
    return sorted(issue, key=lambda x: (x["pdf_page"] or 0, int(x["id"].rsplit("-", 1)[1])))


def convert(entry: dict, issue: list[dict], scan=None) -> tuple[str, str, dict, list[str]]:
    """The page for one entry. With `scan` (scan_treaties.py) it reads (path, first, last) in place of the reader of digital PDFs."""
    ident = entry["id"]
    path = archive.path_of(entry)
    here = issue.index(next(x for x in issue if x["id"] == ident))
    after = next((x for x in issue[here + 1:] if (x["pdf_page"] or 0) > 0), None)
    length = pages(path)
    if any((x["pdf_page"] or 0) > length for x in issue):
        issue = renumbered(issue, length)
        entry = next(x for x in issue if x["id"] == ident)
        here = issue.index(entry)
        after = next((x for x in issue[here + 1:] if (x["pdf_page"] or 0) > 0), None)
    first = entry["pdf_page"]
    # The number of pages in the index is wrong where a supplement follows, so the last entry goes to the end of the issue.
    last = after["pdf_page"] if after else length
    if last - first > 700:
        return ident, "", {}, [f"{last - first + 1} pages: not tried"]
    reader = scan(path, first, last) if scan else Reader(str(path), first, last, FRAME, columns=True)
    if reader.scanned:
        return ident, "", {}, ["a scan"]
    errors = []
    begin = None
    for x in issue[:here + 1]:  # notices with the same beginning can follow each other on a page
        if x["pdf_page"] == first:
            at = find(reader.items, x["title"], 0 if begin is None else begin + 1)
            if at is None and x is not issue[here] and plain(x["title"])[:60] != plain(entry["title"])[:60]:
                continue
            begin = at
            if at is None:
                break
    if begin is None:
        begin = placed(reader.items, entry, issue, first)
    if begin is None:
        if not scan and "Anlageband zum" in pdf_text(path, "-l", "1")[:400]:
            return ident, "", {}, ["the source has only the supplement of this issue, not the issue"]
        return ident, "", {}, [f"the beginning was not found on PDF page {first}"]
    end = find(reader.items, after["title"], begin + 1) if after else None
    if after and end is None:
        end = placed(reader.items, after, issue, last)
    if after and (end is None or end <= begin):
        # The archive leaves the other documents of a page white, so a document can end with its file.
        alone = path.parent == archive.FOLDER and not any(
            isinstance(x, Line) and (x.centre or x.bold) and re.match(r"(?:\w+ )?(?:Bekanntmachung|Gesetz|Verordnung|Berichtigung)\b", x.text.strip()) and len(x.text) < 90
            for x in reader.items[begin + 1:] if getattr(x, "leaf", 0) == length and x.leaf > first)
        after, end = (None, None) if alone else (after, None)
    if after and end is None:
        return ident, "", {}, [f"the end was not found: “{after['title'][:60]}” on PDF page {last}"]
    raw = reader.raw() if scan else pdf_text(path, "-raw", "-f", str(first), "-l", str(last))
    errors += compared(reader, raw)
    reader.items = reader.items[begin:end]
    if scan and (more := next((x.text for x in reader.items[max(8, len(reader.items) - 6):] if isinstance(x, Line) and (x.centre or x.bold)
                               and re.match(r"(?:\w+ )?(?:Bekanntmachung|Gesetz|Verordnung|Berichtigung)(?: (?:über|zu|der|des|zur|zum)\b.*)?$", x.text.strip())), None)):
        errors.append(f"another notice begins at the end: “{more[:60]}”")
    at, more = INSERTED.get((entry["year"], entry["number"]), (0, 0))
    reader.items = [x for x in reader.items if not at <= getattr(x, "leaf", 0) < at + more]
    leaf = [x for x in reader.items if getattr(x, "leaf", 0) == length]
    if not after and any(ADVERT.search(_text(x)) for x in leaf) and not any(re.match(r"\s*(?:Artikel|Geschehen|§|Für die|Im Auftrag)", _text(x)) for x in leaf):
        reader.items = [x for x in reader.items if getattr(x, "leaf", 0) != length]  # the last page has only advertisements of the publisher
    if not after and (adverts := next((i for i, x in enumerate(reader.items) if ADVERT.search(_text(x))), None)):
        errors.append(f"an advertisement of the publisher: “{_text(reader.items[adverts])[:60]}”")
    body, facts, more = page_of(reader, ident, entry["title"], raw)
    if not scan and (wrong := WRONG_LETTERS.findall(body)):
        more.append(f"letters that the PDF does not name rightly: “{wrong[0]}”")
    if len(mixed := scrambled(body)) > (2 if scan else 0):  # in a scan one can be a word that was read wrongly, and is listed as uncertain
        more.append(f"two lines are printed over each other: “{mixed[0][:40]}”")
    return ident, body, facts, errors + more


def page_of(reader: Reader, ident: str, title: str, raw: str) -> tuple[str, dict, list[str]]:
    """The page for what the reader holds: the German wording, what else is printed, and what is wrong with it."""
    errors = order(reader.items, raw, getattr(reader, "few", 0.04))
    reader.dropped = []
    before = letters("".join(_text(x) for x in reader.items))
    reader.only_german()
    pictures = reader.pictures
    nodes = wrap(reader.nodes())
    body = render_body(Law(ident, "germany", "de", "", "as_enacted", Source("", "", "", "", "", ""), body=nodes), {}, lambda run: None).split("\n", 1)[1].lstrip("\n")
    ours = letters("".join(check.page_words(body)) + "".join(reader.dropped))
    if ours != before:
        errors.append(f"page: letters lost {dict((before - ours).most_common(8))}, added {dict((ours - before).most_common(8))}")
    opening = re.match(r"## (.*?) <span[^>]*>\n+", body)
    if opening and plain(re.sub(r"<[^>]*>", "", opening[1])) == plain(title):
        body = body[opening.end():]  # the title of the page
    errors += [n for n in reader.notes if "turned" in n]
    notice = re.search(r"nachstehend[^.]{0,160}?veröffentlicht|veröffentlicht[^.]{0,40}?nachstehend", re.sub(r"\s+", " ", body))
    if notice and len(re.sub(r"\s+", " ", body)) - notice.end() < 500:
        errors.append("the notice speaks of a treaty that does not follow")
    if reader.lists and not re.search(r"zwischen der (?:Regierung der )?Bundesrepublik|\bdeutsch-", title):  # some languages of a neighbour have few short words too
        errors.append(f"a list of names was taken for another language on page {', '.join(map(str, reader.lists))} of the PDF")
    if SCRAMBLED.search(body):  # PDF files hold these scripts in the order of the glyphs, not of the letters
        errors.append("words in a script that the PDF holds in the wrong order")
    if "\ufffd" in body:
        errors.append("letters that the PDF does not name")
    german = sum(n for lang, n in ((language_of(x), len(_text(x).split())) for x in reader.items) if lang == "Deutsch")
    facts = {"foreign": [lang for lang, n in reader.foreign.most_common() if n > 30], "pictures": pictures, "alone": reader.alone, "german": german, "size": len(body)}
    return body, facts, errors


def language_of(item) -> str | None:
    from germany.gazette_pdf import language
    return language(_text(item))[0] or "Deutsch"


def _text(item) -> str:
    if isinstance(item, Line):
        return item.text
    from common.law_model import flatten
    return " ".join(flatten(c) for row in item.rows for c in row)


def write(x: dict, body: str, facts: dict, more: dict) -> None:
    path = archive.path_of(x)
    place = f"#page={x['pdf_page']}" if x["pdf_page"] <= pages(path) else ""  # else it is the printed number: see renumbered()
    fields = {
        "title": x["title"], "kind": kind_of(x["title"]), "category": subject(x["title"]),
        "publication_date": (x["law_date"] or x["date"] or "")[:10], "published_on": (x["date"] or "")[:10],
        "published_in": [f"BGBl. {x['year']} II Nr. {x['number']}, S. {x['page']}"], "other_languages": facts["foreign"],
        "pictures_left_out": facts["pictures"] or None, "text_version": "as_enacted", "source_name": "Bundesgesetzblatt Teil II",
        "source_url": archive.LINK + archive.name(x) if path.parent == archive.FOLDER else f"https://media.offenegesetze.de/bgbl2/{x['year']}/{path.name}{place}",
        "source_retrieved_at": datetime.date.fromtimestamp(path.stat().st_mtime).isoformat(),
        **more,
    }
    OUT.mkdir(parents=True, exist_ok=True)
    head = render_frontmatter([f"{k}: {json.dumps(v, ensure_ascii=False)}" for k, v in fields.items() if v not in (None, "", [])])
    (OUT / f"{x['id']}.md").write_text(f"{head}# {x['title']}\n\n{body}", encoding="utf-8", newline="\n")


def drop(path: Path) -> None:
    """Takes away a text that fails the checks now. A page that says that the text is missing stays; see missing.py."""
    if path.exists() and "\nmissing_text: true" not in path.read_text(encoding="utf-8").split("\n---\n", 1)[0]:
        path.unlink()


def safe(job):
    try:
        return convert(*job)
    except Exception as error:  # noqa: BLE001 - every entry that fails is reported
        return job[0]["id"], "", {}, [repr(error)[:300]]


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--id", action="append")
    parser.add_argument("--year", type=int, action="append")
    parser.add_argument("--list", action="store_true")
    parser.add_argument("--every", type=int, default=1, help="a sample: every n-th entry")
    parser.add_argument("--max-pages", type=int, default=1000, help="a sample: only entries of at most so many pages")
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    wanted, issues = entries()
    if args.list:
        print(len(wanted), "entries with a treaty since", FIRST_DIGITAL, "in", len({(x["year"], x["number"]) for x in wanted}), "issues")
        print(Counter(kind_of(x["title"]) for x in wanted), sorted(Counter(x["year"] for x in wanted).items()))
        return 0
    wanted = [x for x in wanted if (not args.id or x["id"] in args.id) and (not args.year or x["year"] in args.year)]
    wanted = [x for x in wanted if (x["num_pages"] or 1) <= args.max_pages][::args.every]
    by_scan = {x["id"] for x in wanted if (p := OUT / f"{x['id']}.md").exists() and "\nrecognised: true\n" in p.read_text(encoding="utf-8")}
    wanted = [x for x in wanted if x["id"] not in by_scan or x["id"] in (args.id or [])]  # the PDF has no letters to read: scan_treaties.py made them
    ready = [x for x in wanted if (RAW / f"bgbl2_{x['year']}_{x['number']}.pdf").exists()]
    with ProcessPoolExecutor(args.workers) as pool:
        results = list(pool.map(safe, [(x, issues[x["year"], x["number"]]) for x in ready], chunksize=2))
    by_id = {x["id"]: x for x in ready}
    failed = {i: e for i, _, _, e in results if e}
    report = RAW / "failed.json"
    known = json.loads(report.read_text(encoding="utf-8")) if report.exists() else {}
    known = {i: e for i, e in known.items() if i not in by_id} | failed
    report.write_text(json.dumps(known, ensure_ascii=False, indent=1), encoding="utf-8")
    for ident, body, facts, errors in results:
        if errors and not args.dry_run:
            drop(OUT / f"{ident}.md")
        if errors or args.dry_run:
            continue
        write(by_id[ident], body, facts, {"generated_by": "pipeline/germany/treaties.py"})
    print(f"{len(results) - len(failed)} of {len(ready)} passed ({len(wanted) - len(ready)} not downloaded)")
    print(Counter(re.sub(r"[\d“”].*|\{.*", "", e[0])[:50] for e in failed.values()))
    for i, e in list(failed.items())[:25]:
        print("FAIL", i, by_id[i]["title"][:70], "|", "; ".join(e)[:230])
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
