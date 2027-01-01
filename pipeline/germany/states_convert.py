#!/usr/bin/env python3
"""The law of Bavaria, Saxony and Brandenburg -> state-laws/, state-regulations/, state-guidelines/ and state-treaties/.

  python pipeline/germany/states_convert.py            all that fetch_states.py has brought so far
  python pipeline/germany/states_convert.py --check    only say what would fail

A text is written only if every word of the source is on the page. What is left out is listed with the reason in
data/germany/states-gaps.md: repealed texts, acts that only change others, texts that cannot be converted.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import zipfile
from collections import Counter
from datetime import date, datetime, timezone
from multiprocessing import Pool
from functools import cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "pipeline"))

from common.frontmatter import render_frontmatter  # noqa: E402
from germany import bavaria, brandenburg, check, saxony  # noqa: E402

RAW = ROOT / "data" / "raw" / "germany" / "states"
PUBLIC = ROOT / "site" / "static"
TODAY = date.today().isoformat()
FOLDERS = {"law": "state-laws", "regulation": "state-regulations", "guideline": "state-guidelines", "treaty": "state-treaties"}
KINDS = {"law": "Gesetz", "regulation": "Rechtsverordnung", "guideline": "Verwaltungsvorschrift", "treaty": "Staatsvertrag"}
SOURCES = {
    "by": ("Bayern", "BAYERN.RECHT (Bayerische Staatskanzlei)", "pipeline/germany/bavaria.py"),
    "sn": ("Sachsen", "REVOSax (Sächsische Staatskanzlei)", "pipeline/germany/saxony.py"),
    "bb": ("Brandenburg", "BRAVORS (Land Brandenburg)", "pipeline/germany/brandenburg.py"),
}
BY_KINDS = {"ges": "law", "rv": "regulation", "vv": "guideline", "vertr": "treaty"}
BB_KINDS = {"gesetze": "law", "verordnungen": "regulation", "verwaltungsvorschriften": "guideline", "vertraege": "treaty"}
UMLAUTS = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss"})


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower().translate(UMLAUTS)).strip("-")


def saxon_kind(f: dict) -> str | None:
    """Saxony numbers its rules: -V in the number is an administrative rule, a V at its end a treaty."""
    number, title = f.get("classification") or "", f["title"]
    if re.search(r"-V\d", number) or (f.get("gazette") or "") in ("SächsABl.", "SächsJMBl.", "MBl."):
        return "guideline"
    for words in (f.get("heading") or "", title):
        words = re.sub(r"^(?:Bekanntmachung|Neufassung) der Neufassung ", "", words)
        if m := re.search(r"^verfassung|staatsvertrag|\bStV\b|abkommen|übereinkommen|vereinbarung|\bvertrag\b|gesetz|(?:ver)?ordnung", words, re.I):
            word = m[0].lower()
            if re.match(r"(?:Bekanntmachung|Entscheidung|Beschluss)\b", title):
                return "guideline"
            return "law" if word in ("gesetz", "verfassung") else "regulation" if word.endswith("ordnung") else "treaty"
    return "guideline" if re.match(r"(?:Bekanntmachung|Entscheidung|Beschluss)\b", title) else None


@cache
def same_names() -> set[str]:
    """Names that Brandenburg uses twice, such as for a treaty and the law that approves it."""
    names = [line.split(" ", 1)[0].removesuffix(".html").split("__", 1)[1] for line in (RAW / "bb" / "list.txt").read_text().splitlines()]
    return {name for name, n in Counter(names).items() if n > 1}


def read(job: tuple[str, str, str]) -> dict:
    state, name, given = job
    path = RAW / state / name
    try:
        if state == "by":
            with zipfile.ZipFile(path) as z:
                xml = [n for n in z.namelist() if n.startswith(("bayportalnorm/", "bayportalvv/")) and n.endswith(".xml")]
                if len(xml) != 1:
                    return {"state": state, "name": name, "errors": [f"{len(xml)} XML files"], "fields": {"title": name}}
                out = RAW / state / "xml" / (path.stem + ".xml")
                out.parent.mkdir(exist_ok=True)
                out.write_bytes(z.read(xml[0]))
            ident, fields, body, errors, more = bavaria.convert(out)
            kind, new = BY_KINDS[given], slug(path.stem)
            url = f"https://www.gesetze-bayern.de/Content/Document/{path.stem}"
        elif state == "sn":
            ident, fields, body, errors, more = saxony.convert(path)
            kind, new = saxon_kind(fields), f"{path.stem}-{slug(re.sub(r'^[0-9]+-?', '', ident))}"[:70].rstrip("-")
            url = f"https://www.revosax.sachsen.de/vorschrift/{ident}"
            more["numbers"] = sorted({path.stem, ident.split("-")[0]})
        else:
            ident, fields, body, errors, more = brandenburg.convert(path)
            kind, (group, own) = BB_KINDS[given.strip("/").split("/")[0]], path.stem.split("__", 1)  # the name can have a "__" too
            new = slug(own) + (f"-{slug(group)}" if own in same_names() else "")
            url = brandenburg.SITE + given
            more["address"] = given
        errors += check.broken_links(body) if state != "by" else []
    except Exception as problem:  # noqa: BLE001  one bad file must not stop the others; it is listed
        return {"state": state, "name": name, "errors": [f"{type(problem).__name__}: {problem}"[:300]], "fields": {"title": name}}
    fetched = datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).date().isoformat()
    return {"state": state, "name": name, "id": f"{state}-{new}", "kind": kind, "url": url, "fetched": fetched,
            "fields": fields, "body": body, "errors": errors, **more}


def jobs() -> list[tuple[str, str, str]]:
    out = []
    if (RAW / "by" / "kinds.txt").exists():
        kinds = dict(line.split() for line in (RAW / "by" / "kinds.txt").read_text().splitlines())
        out += [("by", f"{k}.zip", v) for k, v in sorted(kinds.items())]
    out += [("sn", p.name, "") for p in sorted((RAW / "sn").glob("*.html"))]
    if (RAW / "bb" / "list.txt").exists():
        for line in (RAW / "bb" / "list.txt").read_text().splitlines():
            name, address = line.split(" ", 1)
            out.append(("bb", name, address.removeprefix(brandenburg.SITE)))
    return [j for j in out if (RAW / j[0] / j[1]).exists()]


def reason(page: dict) -> str | None:
    """Why a text is not on the site, or None."""
    f = page["fields"]
    if page["errors"]:
        if page["errors"] == ["no text on the page"]:
            return "Teil einer anderen Vorschrift, in der Quelle ohne eigenen Text"
        return "nicht umgewandelt: " + "; ".join(page["errors"])[:200]
    if page["state"] == "bb" and re.fullmatch(r"# .*\s+- Kein Text vorhanden\.\s*", page["body"]):
        return "in der Quelle ohne Text („Kein Text vorhanden“)"
    if f.get("last_day") and f["last_day"] < TODAY:
        return f"außer Kraft seit Ablauf des {f['last_day']}"
    if page["state"] == "bb" and (ended := re.search(r"Außer Kraft getreten am (\d+\. \w+ \d{4})", f.get("status") or "")):
        return f"außer Kraft seit: {ended[1]}"
    if page["state"] == "sn" and not f.get("classification") and only_changes(f["title"], page["body"]):
        return "ohne Nummer im systematischen Verzeichnis des Landes: ändert nur andere Vorschriften oder berichtigt sie"
    if page["kind"] is None:
        return "Art der Vorschrift nicht bestimmbar"
    return None


CHANGE = re.compile(r"[Ää]nderung|\bÄnd\b|Berichti|Aufhebung|Anpassung|Bereinigung")
ORDER = re.compile(r"\b(?:wird|werden)\b[^.]{0,200}\b(?:geändert|aufgehoben|ersetzt|gestrichen|eingefügt|angefügt|gefasst)\b|\b(?:tritt|treten)\b[^.]{0,200}\baußer Kraft")
# What comes with a change: from when it applies, that the whole is printed anew, how to go over to it.
BESIDE = re.compile(r"(?:In|Außer)-?\s?-?Kraft|bekanntmachung|Neufassung|Übergang|Schlu(?:ss|ß)|Einschränkung|Ermächtigung|Weitergeltung", re.I)
SHORT = re.compile(r"\b(?:tritt|treten)\b[^.]{0,300}\bin Kraft|\b(?:Wortlaut|Neufassung)\b[^.]{0,300}\bbekannt|Grundrecht")


def only_changes(title: str, body: str) -> bool:
    """Whether a Saxon act without a number in the register only changes or corrects others. Protected areas have no number either."""
    text, depth = [], 0
    for sign in body:  # without the new wording that it quotes
        depth += sign == "„"
        if not depth:
            text.append(sign)
        depth -= sign in "“”" and depth > 0
    own = []
    for part in re.split(r"^#{2,5} (?=Artikel|Art\.|§)", "".join(text), flags=re.M)[1:]:
        head, _, rest = part.partition("\n")
        if not (BESIDE.search(head) or CHANGE.search(head) or ORDER.search(rest) or len(rest) < 900 and SHORT.search(rest)) and len(re.sub(r"\W", "", rest)) > 60:
            own.append(head)
    if CHANGE.search(title):  # the boundary of a protected area is drawn anew in sections of its own
        return not any(re.match(r"§ [12]\b", head) for head in own)
    return not own and bool(ORDER.search(body))


LINK = re.compile(r"\[((?:\\.|[^\]\\])*)\]\(((?:bayern:|https?:)[^)\s]*)\)")


def federal_abbreviations() -> dict[str, str]:
    """Abbreviation -> page of the federal law or regulation, where only one has it. BAYERN.RECHT writes "SGB VIII", the federal site "SGB 8"."""
    found: dict[str, set[str]] = {}
    for folder in ("laws", "regulations"):
        for path in (ROOT / folder / "germany").glob("*.md"):
            head = path.read_text(encoding="utf-8").split("\n---", 1)[0]
            if "\nlast_day:" in head or "\nmissing_text:" in head:
                continue
            names = set(re.findall(r'^abbreviation: "([^"]+)"', head, re.M))
            for line in re.findall(r"^abbreviations: (\[.*\])", head, re.M):
                names |= set(json.loads(line))
            for name in names:
                if m := re.fullmatch(r"SGB (\d+)", name):
                    names = names | {"SGB " + brandenburg.roman(int(m[1])).upper()}
            for name in names:
                found.setdefault(name, set()).add(f"{folder}/germany/{path.stem}")
    return {name: next(iter(pages)) for name, pages in found.items() if len(pages) == 1}


class Links:
    """References that the source itself makes: to our page if the text is here, otherwise to the official site."""

    def __init__(self, pages: list[dict]):
        self.pages = {(p["state"], p["name"].removesuffix(".zip")): p for p in pages}
        self.saxon = {n: p for p in pages if p["state"] == "sn" for n in p["numbers"]}
        self.brandenburg = {p["address"]: p for p in pages if p["state"] == "bb"}
        file = RAW / "sn" / "federal.json"
        self.federal = json.loads(file.read_text()) if file.exists() else {}
        self.abbreviations = federal_abbreviations()
        self.count: Counter = Counter()

    def ours(self, page: dict, goal: dict, place: str = "") -> str:
        folder = FOLDERS[goal["kind"]]
        return (f"./{goal['id']}.md" if page["kind"] == goal["kind"] else f"../../{folder}/germany/{goal['id']}.md") + place

    def resolve(self, page: dict, url: str) -> str | None:
        if url.startswith("bayern:"):
            goal, _, number = url.removeprefix("bayern:").partition("#")
            found = self.pages.get(("by", goal))
            if found is None and not number and (goal := self.abbreviations.get(goal.replace("_", " "))):
                return f"../../{goal}.md"
            if found is None or found is page:
                return None
            if number:
                anchor = found["anchors"].get(number)
                return self.ours(page, found, "#" + anchor) if anchor and f'id="{anchor}"' in found["body"] else None
            return self.ours(page, found)
        if m := re.match(r"https://www\.revosax\.sachsen\.de/federal_laws/(\d+)/redirect", url):
            goal = self.federal.get(m[1])
            if not goal:
                return url
            slug_ = re.match(r"https?://www\.gesetze-im-internet\.de/([\w-]+)/?(?:index\.html)?$", goal)
            for folder in ("laws", "regulations") if slug_ else ():
                if (ROOT / folder / "germany" / f"{slug_[1]}.md").exists():
                    return f"../../{folder}/germany/{slug_[1]}.md"
            return goal
        if m := re.match(r"https://www\.revosax\.sachsen\.de/(?:vorschrift/|Text\.link\?stid=)(\d+)[^#]*$", url):
            found = self.saxon.get(m[1])
            return self.ours(page, found) if found and found is not page else url if not found else None
        if url.startswith(brandenburg.SITE):
            address = re.sub(r"/(?=$|#)", "", url.removeprefix(brandenburg.SITE)).split("#")[0]
            found = self.brandenburg.get(address)
            return self.ours(page, found) if found and found is not page else url if not found else None
        return url

    def rewrite(self, page: dict) -> str:
        def one(m: re.Match) -> str:
            goal = self.resolve(page, m[2])
            self.count["none" if goal is None else "here" if goal.startswith(".") else "official"] += 1
            return f"[{m[1]}]({goal})" if goal else m[1]
        return LINK.sub(one, page["body"])


def pictures(page: dict) -> tuple[str, list[str]]:
    """Copies what a text shows. Returns the text, and what the source does not deliver: there the page leads to the original."""
    body, lost = page["body"], []

    def instead(address: str, name: str) -> None:
        nonlocal body
        body = re.sub(rf'<img src="{re.escape(address)}" alt="([^"]*)" />', lambda m: f"[{m[1]} (nur im Original)]({page['url']})", body)
        body = body.replace(f"]({address})", f"]({page['url']})")
        lost.append(name)

    if page["state"] == "by":
        if page["files"]:
            with zipfile.ZipFile(RAW / "by" / page["name"]) as z:
                inside = {n.rsplit("/", 1)[-1]: n for n in z.namelist()}
                for name in set(page["files"]):
                    if name in inside:
                        target = PUBLIC / "img" / "germany" / "bayern" / name
                        target.parent.mkdir(parents=True, exist_ok=True)
                        target.write_bytes(z.read(inside[name]))
                    else:
                        instead(f"{bavaria.FILES}/{name}", name)
        return body, lost
    cls = saxony.Page if page["state"] == "sn" else brandenburg.Page
    for source in set(page["files"]):
        name = cls.picture(source)
        found = next(iter((RAW / page["state"] / "files").glob(name + ("" if "." in name else ".*"))), None)
        if found is None:
            instead(f"{cls.folder}/{name}", source)
            continue
        target = PUBLIC / cls.folder.strip("/") / found.name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(found.read_bytes())
        body = body.replace(f'"{cls.folder}/{name}"', f'"{cls.folder}/{found.name}"')
    return body, lost


def pictures_apart(body: str) -> str:
    """Markdown takes the lines after one that holds only a picture for HTML too, up to the next blank line."""
    return re.sub(r"(?m)^(\s*- (?:<img [^>]*/>\s*?)+)\n(?=[^\n])", r"\1\n\n", body)


# A file on the official site that a text leads to: an annex that exists only there.
FILE = re.compile(r"\]\(https://(?:www\.gesetze-bayern\.de/Content/Resource|www\.revosax\.sachsen\.de/(?:GetAttachment|attachments/)|bravors\.brandenburg\.de/(?:fm|sixcms/media\.php)/)[^)\s]*\)")


def front(page: dict) -> str:
    f, (state, source, program) = page["fields"], SOURCES[page["state"]]
    later = f.get("this_version_from") if (f.get("this_version_from") or "") > TODAY else None
    fields = {
        "title": f["title"], "state": state, "kind": (re.match(r"Bekanntmachung\b|Entscheidung\b|Beschluss\b|(?=)", f["title"])[0] if page["kind"] == "guideline" else "") or KINDS[page["kind"]], "abbreviation": f.get("abbreviation"),
        "publication_date": f.get("publication_date"), "text_from": later, "this_version_from": None if later else f.get("this_version_from"),
        "last_day": f.get("last_day"), "ending_kind": "expired" if f.get("last_day") else None,
        "status": f.get("status"), "classification": f.get("classification"), "text_version": "consolidated",
        "annex_files": len(set(FILE.findall(page["body"]))) or None, "pictures_missing": page.get("pictures_missing"),
        "source_name": source, "source_url": page["url"], "source_retrieved_at": page["fetched"], "generated_by": program,
    }
    return render_frontmatter([f"{k}: {json.dumps(v, ensure_ascii=False)}" for k, v in fields.items() if v])


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    with Pool() as pool:
        pages = pool.map(read, jobs(), chunksize=16)
    out = [(p, why) for p in pages if (why := reason(p))]
    left = {id(p) for p, _ in out}
    good = [p for p in pages if id(p) not in left]
    twice = [i for i, n in Counter(p["id"] for p in good).items() if n > 1]
    if twice:
        raise SystemExit(f"the same address twice: {twice[:9]}")
    if not args.check:
        partly = []
        for page in good:
            page["body"], lost = pictures(page)
            if lost:
                partly.append((page, lost))
                page["pictures_missing"] = len(lost)
        links = Links(good)
        for folder in FOLDERS.values():
            target = ROOT / folder / "germany"
            target.mkdir(parents=True, exist_ok=True)
            for old in target.glob("*.md"):
                if old.name not in ("index.md", "page.md"):
                    old.unlink()
        for page in good:
            body = pictures_apart(links.rewrite(page))
            (ROOT / FOLDERS[page["kind"]] / "germany" / f"{page['id']}.md").write_text(front(page) + body, encoding="utf-8", newline="\n")
        print("links", dict(links.count))
        lines = ["# States: what is not on the site", "", "Written by pipeline/germany/states_convert.py.", ""]
        for state, (label, *_) in SOURCES.items():
            rows = [(p, why) for p, why in out if p["state"] == state]
            lines += [f"## {label}: {len(rows)}", ""] + [f"- {p['fields'].get('title') or p['name']} ({p.get('url') or p['name']}): {why}" for p, why in rows] + [""]
        lines += [f"## Pictures and files that the source does not deliver: {len(partly)} texts", ""]
        lines += [f"- {p['fields']['title']} ({p['url']}): {', '.join(sorted(lost))}" for p, lost in partly]
        print("pictures missing in", len(partly))
        (ROOT / "data" / "germany" / "states-gaps.md").write_text("\n".join(lines), encoding="utf-8")
    print("pages", dict(Counter((p["state"], p["kind"]) for p in good)))
    print("left out", dict(Counter((p["state"], re.split(r":| seit", why)[0]) for p, why in out)))
    for p, why in [x for x in out if x[1].startswith(("nicht", "Art", "Bild", "Datei"))]:
        print("  ", p["state"], p["name"], p["fields"].get("title", "")[:50], "|", why[:200])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
