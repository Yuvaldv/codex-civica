#!/usr/bin/env python3
"""What a reader can do about a text that is missing: why it is missing, where the original is, and who can help.

  python pipeline/germany/missing.py     # after convert.py --all, gazette_texts.py and scan_texts.py, before gaps_more.py

- Laws, regulations and notices of which the source has only the heading: a page with `missing_text: true`. This script
  writes the part between the title and the notes of the source; running it again replaces that part.
- Treaties whose text is not here: a page of the same kind, with a link to the page of the official gazette. The scripts
  that convert treaties replace it by the text.
"""
from __future__ import annotations

import datetime
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "pipeline"))

from common.frontmatter import render_frontmatter  # noqa: E402
from germany import signs  # noqa: E402
from germany import archive, recent_treaties  # noqa: E402
from germany.scan_treaties import cut_off, file_of  # noqa: E402
from germany.treaties import FIRST_DIGITAL, entries, kind_of, subject  # noqa: E402

NOTES = "\n## Hinweise der Quelle "
OURS = "contact@justsocial.io"
TREATIES = ROOT / "treaties/germany"
RAW = ROOT / "data/raw/germany"


def link(text: str, url: str) -> str:
    return f"[{text}]({url.replace('(', '%28').replace(')', '%29').replace(' ', '%20')})"


def reach(name: str, url: str, address: str, phone: str = "", mail: str = "", form: str = "") -> str:
    ways = [phone and f"Telefon {phone}", mail and "E-Mail " + link(mail, "mailto:" + mail), form and link("Kontaktformular", form)]
    return f"{link(name, url)}, {address}; " + ", ".join(w for w in ways if w)


# Only what these bodies print on their own pages; the pages were read on this day.
READ_ON = "30. Dezember 2026"
BFJ = reach("Bundesamt für Justiz", "https://www.bundesjustizamt.de/DE/ServiceGSB/Impressum/Impressum_node.html", "Adenauerallee 99–103, 53113 Bonn",
            "+49 228 99 410-40", "poststelle@bfj.bund.de", "https://www.bundesjustizamt.de/DE/DasBfJ/Kontakt/Kontakt_node.html")
BANZ = reach("Bundesanzeiger Verlag", "https://www.bundesanzeiger.de/pub/de/impressum", "Postfach 10 05 34, 50445 Köln",
             "0800 1234339 (aus dem Ausland +49 221 97668-0)", "service@bundesanzeiger.de")
BAF = reach("Bundesaufsichtsamt für Flugsicherung", "https://www.baf.bund.de/DE/Service/Impressum/impressum_node.html", "Monzastraße 1, 63225 Langen",
            "+49 6103 8043-0", "poststelle@baf.bund.de")
GDWS = reach("Generaldirektion Wasserstraßen und Schifffahrt", "https://www.gdws.wsv.bund.de/DE/service-navi/impressum/Impressum.html",
             "Am Propsthof 51, 53121 Bonn", "0228 70-900", "gdws@wsv.bund.de")
MOSEL = reach("Sekretariat der Moselkommission", "https://www.moselkommission.org/index.php?id=250", "Franz-Ludwig-Straße 21, 54290 Trier",
              "+49 651 979416-0", "info@moselkommission.org")
DNB = reach("Deutsche Nationalbibliothek", "https://www.dnb.de/DE/Service/Impressum/impressum_node.html", "Adickesallee 1, 60322 Frankfurt am Main",
            "+49 69 1525-0", "postfach@dnb.de")
ARCHIVE = link("Bundesarchiv", "https://www.bundesarchiv.de/impressum/") + ", Potsdamer Straße 1, 56075 Koblenz; Telefon +49 261 505-0, " + link(
    "Kontaktformular", "https://www.bundesarchiv.de/kontakt/kontaktformular-bundesarchiv/")
ARCHIVE_AA = ("Das " + link("Politische Archiv des Auswärtigen Amts", "https://archiv.diplo.de/arc-de/das-politische-archiv/kontakt")
              + " bewahrt die völkerrechtlichen Verträge auf; Telefon +49 30 1817-2179, schriftliche Anfragen über seine Kontaktseite")
BAVARIA = reach("Bayerische Staatskanzlei", "https://www.verkuendung-bayern.de/service/impressum/", "Postfach 220011, 80535 München",
                "+49 89 2165-0", "BAYERN.RECHT@stk.bayern.de")
HESSE = reach("Hessischer Landtag", "https://hessischer-landtag.de/kontakt", "Schlossplatz 1–3, 65183 Wiesbaden", "+49 611 350-0", "poststelle@ltg.hessen.de")
BREMEN = reach("Bremische Bürgerschaft", "https://www.bremische-buergerschaft.de/", "Am Markt 20, 28195 Bremen", "+49 421 361-20200",
               "office@buergerschaft.bremen.de")
SOUTHWEST = reach("Bibliothek des Landtags von Baden-Württemberg", "https://www.landtag-bw.de/de/besucher/impressum",
                  "Konrad-Adenauer-Straße 3, 70173 Stuttgart", "+49 711 2063-0", "bibliothek@landtag-bw.de")
PALATINATE = reach("Bibliothek des Landtags Rheinland-Pfalz", "https://landtag-rlp.de/de/service/bibliothek.htm",
                   "Diether-von-Isenburg-Straße 1, 55116 Mainz", "06131 208-2257", "bibliothek@landtag.rlp.de")

# How the citation of a state gazette begins -> who can help with its originals.
STATES = {"GVBl BY": BAVARIA, "GVBl HE": HESSE, "BremGBl": BREMEN, "RegBl WB": SOUTHWEST, "RegBl WH": SOUTHWEST, "BAGVBl": SOUTHWEST,
          "GVBl RP": PALATINATE}
# The original of a text on the internet, looked at page by page: id -> (what it is, the page of the file).
BY = "https://www.verkuendung-bayern.de/files/gvbl/"
ORIGINALS = {
    "g21_by": ("Bayerisches Gesetz- und Verordnungsblatt Nr. 11/1946, S. 180", BY + "1946/11/gvbl-1946-11.pdf#page=4"),
    "nsahndg_by": ("Bayerisches Gesetz- und Verordnungsblatt Nr. 11/1946, S. 182", BY + "1946/11/gvbl-1946-11.pdf#page=6"),
    "nsunrg_by_2": ("Bayerisches Gesetz- und Verordnungsblatt Nr. 7/1947, S. 81", BY + "1947/07/gvbl-1947-07.pdf#page=5"),
    "famnamv_by_3": ("Bayerisches Gesetz- und Verordnungsblatt Nr. 3/1948, S. 15", BY + "1948/03/gvbl-1948-03.pdf#page=3"),
    "zt_1986": ("Bundesgesetzblatt 1986 Teil II Nr. 30, S. 897", "https://media.offenegesetze.de/bgbl2/1986/bgbl2_1986_30.pdf#page=5"),
}
REASON = re.compile(r"[ÜU]berschrift .*aufgenommen|aufgenommen.*[ÜU]berschrift|kein Textnachweis|nicht nachgewiesen|nur solche Vorschriften", re.S)


def notes_of(page: str) -> list[str]:
    """The notes of the source, as it wrote them, one for each of its lines."""
    part = page.split(NOTES, 1)[1] if NOTES in page else ""
    return [x.strip() for note in re.findall(r"<small>(.*?)</small>", part, re.S) for x in re.split(r"<br\s*/?>", note) if x.strip()]


def authority(ident: str) -> tuple[str, str] | None:
    if ident.startswith("luftvodv_"):
        return "Bei der Fachbehörde nachfragen.", f"Für Flugverfahren ist zuständig: {BAF}."
    if ident.startswith("moselschabg"):
        return "Bei der Moselkommission nachfragen.", f"Sie befasst sich mit den Schifffahrtsabgaben auf der Mosel: {MOSEL}."
    if "lots" in ident or ident == "nordbinschhfv":
        return "Bei der Fachbehörde nachfragen.", f"{GDWS}."
    return None


def body(ident: str, meta: dict, notes: list[str]) -> str:
    cited = meta.get("published_in", [])
    place = cited[0] if cited else ""
    state = next((who for begin, who in STATES.items() if place.startswith(begin)), None)
    original = ORIGINALS.get(ident)
    quoted = [n for n in notes if REASON.search(n)]
    reasons = ["Unsere Quelle, Gesetze im Internet, enthält nur die Überschrift" + (
        ". Sie schreibt dazu: " + " ".join(f"„{n}“" for n in quoted) if quoted else ". Einen Grund nennt sie nicht.")]
    if original:
        reasons.append("Das Original haben wir als gescannte Seiten gefunden. Ihr Text ist hier noch nicht übernommen.")
    elif place.startswith("BAnz"):
        reasons.append("Der Text steht im Bundesanzeiger. Eine frei zugängliche digitale Ausgabe dieses Heftes haben wir nicht gefunden.")
    elif place:
        reasons.append("Eine digitale Ausgabe des Originals, die wir prüfen und übernehmen konnten, haben wir nicht gefunden.")
    else:
        reasons.append("Die Quelle nennt auch nicht, wo der Text veröffentlicht wurde.")
    name = f"„{place}“" if place else "den Titel" + (f" und das Datum {'.'.join(reversed(meta['publication_date'].split('-')))}" if "publication_date" in meta else "")
    steps = []
    if original:
        steps.append(("Das Original lesen.", f"{link(original[0], original[1])}. Spätere Änderungen sind darin nicht enthalten."))
    if place.startswith("BAnz"):
        steps.append(("Einen Ausdruck bestellen.", f"Der Bundesanzeiger Verlag liefert Ausdrucke einzelner Veröffentlichungen. Nennen Sie die Fundstelle {name}: {BANZ}."))
    if who := authority(ident):
        steps.append(who)
    if state:
        steps.append(("Beim Land nachfragen.", f"Der Text wurde in einem Gesetzblatt des Landes veröffentlicht. Nennen Sie die Fundstelle {name}: {state}."))
    if place.startswith("RGBl I"):  # both parts, from 1922
        steps.append(("Im Reichsgesetzblatt nachsehen.", f"Die {link('Österreichische Nationalbibliothek (ALEX)', 'https://alex.onb.ac.at/')} zeigt das deutsche "
                      f"Reichsgesetzblatt ab 1922 kostenlos als Bild. Suchen Sie dort die Fundstelle {name}."))
    steps.append(("Beim Bundesamt für Justiz nachfragen.", f"Es gibt Gesetze im Internet mit heraus. Nennen Sie {'die Fundstelle ' if place else ''}{name}: {BFJ}."))
    if place[:4] in ("RGBl", "RBes", "GBl ", "VOBl") or not place:
        steps.append(("Beim Bundesarchiv nachfragen.", f"{ARCHIVE}."))
    year = re.search(r"\b(1[89]|20)\d\d\b", place or meta.get("publication_date", ""))
    if year and int(year[0]) >= 1913:
        steps.append(("In einer Bibliothek suchen.", f"Die Deutsche Nationalbibliothek sammelt, was seit 1913 in Deutschland veröffentlicht wird: {DNB}. Auch juristische Bibliotheken haben alte Gesetzblätter."))
    else:
        steps.append(("In einer Bibliothek suchen.", "Juristische Bibliotheken haben alte Gesetzblätter."))
    files = [link("Eintrag bei Gesetze im Internet", meta["source_url"])]
    if original:
        files.insert(0, f"{link(original[0], original[1])} (PDF)")
    seen = dict.fromkeys(re.findall(r"\b(20[2-9]\d) I Nr\. (\d+)", " ".join([*notes, *meta.get("amended", []), *meta.get("ending", [])])))
    files += [f"{link(f'BGBl. {y} I Nr. {n}', f'https://www.recht.bund.de/bgbl/1/{y}/{n}/VO.html')} (von der Quelle als Änderung genannt)" for y, n in seen if int(y) >= 2023]
    gap = "Der gesamte Wortlaut. Bekannt sind nur der Titel und die Angaben oben auf dieser Seite." + (f" Fundstelle: {'; '.join(cited)}." if cited else "")
    return sections(gap, reasons, steps, files)


def sections(gap: str, reasons: list[str], steps: list[tuple[str, str]], files: list[str]) -> str:
    """The same for every page. `steps`: the most useful first, as (what, how)."""
    steps = [*steps, ("Bevor Sie sich auf den Text stützen:", "Lassen Sie sich anwaltlich beraten. Ob er heute gilt, haben wir nicht geprüft."),
             ("Sie haben den Text gefunden?", f"Schicken Sie ihn uns: {link(OURS, 'mailto:' + OURS)}. Wir prüfen ihn und ergänzen diese Seite.")]
    part = lambda title, anchor, lines: [f'## {title} <span id="{anchor}" />', "", *(f"- {x}" for x in lines), ""]  # noqa: E731
    return "\n".join([
        "**Der Text fehlt hier noch.**", "",
        *part("Was fehlt", "was-fehlt", [gap]), *part("Warum er fehlt", "warum-er-fehlt", reasons),
        *part("Was Sie tun können", "was-sie-tun-koennen", [f"**{what}** {how}" for what, how in steps]),
        *part("Amtliche Quellen", "amtliche-quellen", files),
        f"<small>Die Kontaktdaten stehen so auf den Seiten der genannten Stellen, abgerufen am {READ_ON}.</small>", ""])


def write_pages() -> int:
    count = 0
    for folder in ("laws", "regulations", "notices"):
        for path in sorted((ROOT / folder / "germany").glob("*.md")):
            text = path.read_text(encoding="utf-8")
            head, page = text.removeprefix("---\n").split("\n---\n", 1) if text.startswith("---\n") else ("", "")
            if "\nmissing_text: true" not in head:
                continue
            meta = {}
            for line in head.split("\n"):
                key, value = line.split(": ", 1)
                try:
                    meta[key] = json.loads(value)
                except json.JSONDecodeError:
                    meta[key] = value
            title = page.split("\n", 1)[0]
            rest = NOTES + page.split(NOTES, 1)[1] if NOTES in page else ""
            path.write_text(f"---\n{head}\n---\n{title}\n\n{body(path.stem, meta, notes_of(page))}{rest}", encoding="utf-8", newline="\n")
            count += 1
    return count


def is_missing(path: Path) -> bool:
    return "\nmissing_text: true" in path.read_text(encoding="utf-8").split("\n---\n", 1)[0]


def held() -> dict[int, list[tuple[int, str, str]]]:
    """What the laws, regulations and notices here have from the Bundesgesetzblatt Teil II: year -> (page, title, address)."""
    out: dict[int, list[tuple[int, str, str]]] = {}
    for folder in ("laws", "regulations", "notices"):
        for path in sorted((ROOT / folder / "germany").glob("*.md")):
            head = path.read_text(encoding="utf-8").split("\n---\n", 1)[0]
            m = re.search(r'^published_in: \["BGBl II (\d{4}), (\d+)"', head, re.M)
            if m and "\nmissing_text: true" not in head:
                out.setdefault(int(m[1]), []).append((int(m[2]), json.loads(re.search(r"^title: (.*)$", head, re.M)[1]), f"/{folder}/germany/{path.stem}"))
    return out


def same(x: dict, issue: list[dict], texts: list[tuple[int, str, str]]) -> list[tuple[str, str]]:
    """The texts here that are printed on the pages of this treaty. On a page that it shares with another one nothing is certain."""
    if not x["page"]:
        return []
    at = [y["page"] for y in issue if y["page"] and y["id"] != x["id"] and " ".join(y["title"].split())[:60] != " ".join(x["title"].split())[:60]]
    if x["page"] in at:
        return []
    end = min((n for n in at if n > x["page"]), default=None)
    end = end or x["page"] + 1
    return [(title, url) for page, title, url in texts if x["page"] <= page < end]


def treaty_page(ident: str, title: str, facts: dict, cited: str, url: str, reasons: list[str], whole: bool, here: tuple = ()) -> str:
    recent = "recht.bund.de" in url
    steps = []
    if here:
        steps.append(("Auf dieser Website steht bereits:", "; ".join(link(t.replace("[", "\\[").replace("]", "\\]"), u) for t, u in here)
                      + ". Das ist der Wortlaut einer anderen amtlichen Quelle. Er kann neuer sein als der im Bundesgesetzblatt, und manchmal ist es nur ein Teil davon, etwa das Gesetz ohne den Vertrag."))
    steps += [("Das Original lesen.", f"{link(cited, url)}" + (". Die Datei enthält nur einen Teil des Heftes." if not whole else "."))]
    if recent:
        steps.append(("Die Seite öffnet sich nicht?", f"Das Bundesgesetzblatt erscheint seit 2023 nur im Internet. Auskunft gibt das {BFJ}."))
    else:
        steps.append(("Das Heft ist unvollständig oder nicht lesbar?", f"Der Verlag des Bundesgesetzblatts hat ein {link('Archiv der Hefte', 'https://www.bgbl.de/')}. Nennen Sie die Fundstelle „{cited}“: {BANZ}."))
    steps.append(("Fragen zum Vertrag?", f"{ARCHIVE_AA}."))
    fields = {"title": title, "kind": kind_of(title), "category": subject(title), **facts, "published_in": [cited], "missing_text": True,
              "source_name": "Bundesgesetzblatt Teil II", "source_url": url, "generated_by": "pipeline/germany/missing.py"}
    head = render_frontmatter([f"{k}: {json.dumps(v, ensure_ascii=False)}" for k, v in fields.items() if v not in (None, "", [])])
    gap = f"Der {'Wortlaut aus dem Bundesgesetzblatt' if here else 'gesamte Wortlaut'}. Bekannt sind nur der Titel und die Fundstelle: {cited}."
    return f"{head}# {title}\n\n{sections(gap, reasons, steps, [link(cited, url) + ('' if recent else ' (PDF)')])}"


UNSURE = "Unser Programm konnte den Text dieses Heftes nicht sicher lesen. Einen Text, der falsch sein könnte, zeigen wir nicht."


def why(x: dict, issue: list[dict], failed: list[str]) -> tuple[list[str], bool]:
    """The reasons, and whether the file of the gazette is whole."""
    ours = file_of(x).parent == archive.FOLDER  # the archive of the publisher has it whole
    if not ours and x["year"] < FIRST_DIGITAL and (any("has only" in e for e in failed) or x["pdf_page"] and file_of(x).exists() and cut_off(x, issue)):
        return ["Das Heft gibt es nur als Scan, und in der Datei, die uns vorliegt, fehlen Seiten dieses Vertrags."], False
    if any("lacks the last page" in e for e in failed):
        return ["Das Heft gibt es nur als Scan, und in der Datei des Verlags fehlt wahrscheinlich das Ende dieses Vertrags."], False
    if any("empty in the source" in e for e in failed):
        return ["Das Heft gibt es nur als Scan, und darin fehlt eine Seite dieses Vertrags."], False
    if failed or x["year"] >= FIRST_DIGITAL:
        return [UNSURE], True
    return ["Das Heft gibt es nur als Scan. Sein Text wird noch mit einer Texterkennung gelesen und geprüft."], True


def write_treaties(only_new: bool = False) -> int:
    """A page for each treaty of the gazette's index that has no text here; those that are not needed any more go."""
    read = lambda path: json.loads(signs(path.read_text(encoding="utf-8"))) if path.exists() else {}  # noqa: E731
    failed = read(RAW / "bgbl2/failed.json") | read(RAW / "bgbl2/scans-failed.json")
    recent_failed = read(RAW / "bgbl/failed.json")
    day = lambda path: datetime.date.fromtimestamp(path.stat().st_mtime).isoformat()  # noqa: E731
    listed_on, recent_on = day(RAW / "bgbl2/index.json"), day(RAW / "bgbl/teil2.json")
    want = {}
    texts = held()
    for issue in entries()[1].values():
        for x in issue:
            if kind_of(x["title"]):
                # For some issues the index has the printed number of the page in place of the page of the file.
                printed = (x["page"] or 0) > 50 and (x["pdf_page"] or 0) >= x["page"] - 5
                place = f"#page={x['pdf_page']}" if x["pdf_page"] and not printed else ""
                facts = {"publication_date": (x["law_date"] or x["date"] or "")[:10], "published_on": (x["date"] or "")[:10], "source_retrieved_at": listed_on}
                cited = f"BGBl. {x['year']} II Nr. {x['number']}" + (f", S. {x['page']}" if x["page"] else "")
                url = f"https://media.offenegesetze.de/bgbl2/{x['year']}/bgbl2_{x['year']}_{x['number']}.pdf{place}"
                if file_of(x).parent == archive.FOLDER:
                    url = archive.LINK + archive.name(x)
                want[x["id"]] = lambda x=x, issue=issue, facts=facts, cited=cited, url=url: treaty_page(x["id"], x["title"], facts, cited, url, *why(x, issue, failed.get(x["id"], [])), tuple(same(x, issue, texts.get(x["year"], []))))
    for number, title in recent_treaties.entries().items():
        year, issue = number.split("/")
        reason = UNSURE if number in recent_failed else "Der Text wird noch übernommen und geprüft."
        want[recent_treaties.name(number)] = lambda number=number, title=title, year=year, issue=issue, reason=reason: treaty_page(
            recent_treaties.name(number), title, {"year": int(year), "source_retrieved_at": recent_on}, f"BGBl. {year} II Nr. {issue}",
            f"https://www.recht.bund.de/bgbl/2/{number}/VO.html", [reason], True)
    here = {p.stem: p for p in TREATIES.glob("bgbl2-*.md")}
    count = 0
    if only_new:  # also safe while treaties are being converted: no page that exists is touched
        for ident in want.keys() - here.keys():
            text = want[ident]()
            try:
                with open(TREATIES / f"{ident}.md", "x", encoding="utf-8", newline="\n") as out:
                    out.write(text)
                count += 1
            except FileExistsError:
                pass
        return count
    for ident, path in here.items():
        if ident not in want and is_missing(path):
            path.unlink()
    for ident, make in want.items():
        if ident not in here or is_missing(here[ident]):
            text, path = make(), TREATIES / f"{ident}.md"
            if ident not in here or path.read_text(encoding="utf-8") != text:
                path.write_text(text, encoding="utf-8", newline="\n")
            count += 1
    return count


if __name__ == "__main__":
    if "--new" in sys.argv:
        print(write_treaties(only_new=True), "treaties without any page have one now")
        raise SystemExit
    print(write_pages(), "pages say what is missing and who can help")
    print(write_treaties(), "treaties have such a page with a link to the gazette")
