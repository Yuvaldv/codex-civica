#!/usr/bin/env python3
"""A page for each German municipality: its website, its local law, its gazette and its administration. The law itself is not here yet.

  python pipeline/germany/municipalities.py <anschriftenverzeichnis.xlsx> [folder of municipal_fetch.py]

Name, address, e-mail and population are those of the statistical offices. Everything else comes from the administration's own website,
and only if that site shows the postcode of the official address. What was found is kept in data/germany/municipal-sites.json, so the
folder is needed only after a new reading.
"""
from __future__ import annotations

import collections
import gzip
import json
import re
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from urllib.parse import quote, urlsplit

try:
    from municipal_fetch import domain, guesses, rows
except ModuleNotFoundError:  # read as part of the package, by the tests
    from germany.municipal_fetch import domain, guesses, rows

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "municipal" / "germany"
FOUND = ROOT / "data" / "germany" / "municipal-sites.json"
LIST = "https://www.destatis.de/DE/Themen/Laender-Regionen/Regionales/Publikationen/Downloads/anschriftenverzeichnis-5119101.html"
LIST_NAME = "Anschriftenverzeichnis der Statistischen Ämter des Bundes und der Länder"
STATES = dict(zip([f"{i:02}" for i in range(1, 17)], [
    "schleswig-holstein", "hamburg", "niedersachsen", "bremen", "nordrhein-westfalen", "hessen", "rheinland-pfalz", "baden-wuerttemberg",
    "bayern", "saarland", "berlin", "brandenburg", "mecklenburg-vorpommern", "sachsen", "sachsen-anhalt", "thueringen"]))
KINDS = {"Kreisangehörige Gemeinde": "Gemeinde", "Stadtkreis": "Kreisfreie Stadt", "Bewohntes gemfr. Gebiet": "Gemeindefreies Gebiet"}

# The words of a link, best first. A single by-law, a form or a piece of news is not the place where the local law stands.
LAW = [r"^(unser |das )?(ortsrecht|stadtrecht|gemeinderecht|dorfrecht|ortsgesetze?|ortsrechtssammlung|stadtrechtssammlung|satzungsrecht)\b.{0,45}$",
       r"^(aktuelle |städtische |gemeindliche |unsere |kommunale )?satzungen\b.{0,45}$", r"^.{0,40}\b(ortsrecht|stadtrecht|satzungen)\b.{0,30}$",
       r"^(satzung|rechtsgrundlagen|rechtsvorschriften)$"]
GAZETTE = [r"^(das |unser )?(amtsblatt|amtsblätter|amtliches mitteilungsblatt|amtliches bekanntmachungsblatt)$", r"^.{0,25}\b(amtsblatt|amtsblätter)\b.{0,25}$",
           r"^(amtliches )?(mitteilungsblatt|mitteilungsblätter)$"]
NOTICES = [r"^(amtliche|öffentliche|ortsübliche|aktuelle)( und (amtliche|öffentliche))? (bekanntmachung(en)?|bekanntgaben?)$", r"^bekanntmachung(en)?$"]
NOT = re.compile(r"\d{4}|@|entwurf|verein|archiv|abonn|bestell|newsletter|anzeige|jagd|stiftung|weiterlesen|mehr|download|städtebau|bauleit|sonstige|bebauung", re.I)
NOT_THERE = re.compile(r"verein|/bad|hallenbad|freibad|abfall|friedhof|abwasser|wasserversorg|bebauung|bauleit|steuer|kita|kinder|schule|feuerwehr|gewerbe|sanierung|stiftung|zweckverband|partei|beirat|impressum|jugend|\.(pdf|docx?|zip|jpe?g)$", re.I)
# One notice or one issue, not the place where they all stand.
ONE_ONLY = re.compile(r"\.(pdf|docx?|zip|jpe?g)($|\?)|item=article|/20\d\d/\d|wahl|action(%5D|\])=detail", re.I)
PHONE = re.compile(r"(?:Tel(?:efon)?(?:nummer|zentrale)?|Fon|☎)\b[\s.:/|]*(?:Nr\.?|Zentrale)?[\s:/|]*((?:\+49|0049|\(?0)[\d\s()/.–-]{5,22}\d)")


def names(href, text):
    """Whether the end of an address has the longest word of the link, as …/bekanntmachungen for "Öffentliche Bekanntmachungen"."""
    word = plain(max(re.split(r"\W+", text.lower()), key=len))[:9]
    return len(word) > 6 and word in plain(urlsplit(href).path.rstrip("/").split("/")[-1].lower())


def pick(pages, patterns, avoid):
    """The best link of a site with its words, or None."""
    best = None
    count = collections.Counter(re.sub(r"[?&]utm_[^#]*", "", href.split("#")[0]) for page in pages for _, href in page["links"])
    gone = {address for page in pages for address in (page["asked"], page["url"]) if page["status"] >= 400}
    homes = {re.sub(r"^https?://(www\.)?|/$", "", address) for page in pages[:1] for address in (page["asked"], page["url"])}
    for page in pages:
        for text, href in page["links"]:
            href = re.sub(r"[?&]utm_[^#]*", "", href.split("#")[0])
            if re.sub(r"^https?://(www\.)?|/$", "", href) in homes or href in gone or (href in (page["asked"], page["url"]) and not names(href, text)):
                continue  # an entry that only opens a menu points at the page it is on
            text = re.sub(r"\s+", " ", re.sub(r"[\u200b\xad»«›‹≫≪>→➔•]", "", text)).strip(" -–|:·")
            if not re.match(r"https?://[\w.-]+\.\w", href) or NOT.search(text) or ONE_ONLY.search(href) or (avoid and NOT_THERE.search(href)):
                continue
            rank = next((i for i, p in enumerate(patterns) if re.match(p, text, re.I)), None)
            if rank is not None and (best is None or (rank, -count[href]) < best[0]):
                best = (rank, -count[href]), text, href
    return best and best[1:]


def number(raw):
    digits = re.sub(r"\D", "", re.sub(r"^(\+49|0049)[\s.-]*(\(0\))?", "0", raw.strip()))
    # Mobile numbers belong to a person, and 0800 and the like say nothing about the office.
    return digits if 6 <= len(digits) <= 14 and digits[0] == "0" and digits[1] not in "01" and not digits.startswith(("015", "016", "017")) else None


def reduce(site):
    """What a page can use of a site: its address, the postcodes it shows, with the telephone that follows each, and the links."""
    pages = [p for p in site["pages"] if p["status"] == 200]
    if not pages:
        return {"error": site["error"] or "empty"}
    codes = {}
    about = [p for p in pages if re.search(r"impressum|kontakt", p["url"] + p["title"], re.I)]
    for page in about + [p for p in pages if p not in about]:
        text = re.sub(r"\s+", " ", page["text"])
        for m in re.finditer(r"(?<!\d)(\d{5})(?= [A-ZÄÖÜ])", text):
            after = PHONE.search(text, m.end())
            after = after if after and after.start() < m.end() + 150 else None
            shown = after and number(after[1]) and re.sub(r"\s+", " ", after[1].replace("–", "-")).strip()
            if shown and after[1].count("(") != after[1].count(")"):
                shown = None
            street = text[max(0, m.start() - 90):m.start()]
            codes.setdefault(m[1], [shown or None, street])
            if shown and not codes[m[1]][0]:
                codes[m[1]] = [shown, street]
    home = pages[0]["url"]
    parts = urlsplit(home)
    out = {"url": f"{parts.scheme}://{parts.netloc}/" if re.search(r"index|start|home|\?", parts.path + "?" * bool(parts.query), re.I) else home,
           "title": pages[0]["title"], "read": site["read"], "codes": codes}
    for key, patterns, avoid in (("law", LAW, True), ("gazette", GAZETTE, False), ("notices", NOTICES, False)):
        if found := pick(site["pages"], patterns, avoid):
            out[key] = found
    if contact := pick(pages, [r"^kontakt$", r"^impressum$"], False):
        out["contact"] = contact
    return out


def reduce_file(path):
    return reduce(json.loads(gzip.decompress(path.read_bytes())))


def plain(text):
    for a, b in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
        text = text.replace(a, b)
    return text


def slug(name):
    return re.sub(r"[^a-z0-9]+", "-", plain(name.lower())).strip("-")


def street_of(row):
    """The longest word of the street, without "straße", which is written in several ways."""
    return max(re.split(r"[^a-z]+", re.sub(r"str(asse|\.|\b).*", "", plain((row[9] or "").lower()))), key=len)


# Larger towns whose e-mail domain is not that of their website, or whose site could not be read: looked up on 1.1.2027.
KNOWN = {"02000000": "www.hamburg.de", "04011000": "www.bremen.de", "04012000": "www.bremerhaven.de", "05120000": "www.remscheid.de", "05122000": "www.solingen.de",
         "05124000": "www.wuppertal.de", "05314000": "www.bonn.de", "05334002": "www.aachen.de", "06412000": "frankfurt.de", "05914000": "www.hagen.de",
         "07314000": "www.ludwigshafen.de", "09562000": "erlangen.de", "12054000": "www.potsdam.de", "16051000": "www.erfurt.de", "16055000": "stadt.weimar.de",
         "05334012": "www.eschweiler.de", "05562004": "www.castrop-rauxel.de", "05562014": "www.gladbeck.de", "05562032": "www.recklinghausen.de", "05954036": "www.witten.de",
         "08317096": "www.offenburg.de", "08136065": "www.schwaebisch-gmuend.de", "08421000": "www.ulm.de"}


def refused(site):
    return bool(re.match(r"robots|status (4(?!04)|5|9)", site.get("error") or ""))


def site_of(row, sites):
    """The website of the administration in this row, if the site shows that it is."""
    own_domain = domain(row[12])
    for name, certain in ((own_domain, True), *((g, False) for g in guesses(row) if "url" not in sites.get(own_domain or "", {}) and not refused(sites.get(own_domain or "", {})))):
        site = sites.get(name or "")
        if not site or "url" not in site:
            continue
        code = site["codes"].get(str(row[10]))
        place = plain(re.split(r"[,(/ ]", row[11] or row[7])[0].lower())
        if code and (certain or (len(street_of(row)) > 3 and street_of(row) in plain(code[1].lower()))):
            return {**site, "phone": code[0]}
        # The address of the office may stand on a page that was not read; the domain is that of the official e-mail.
        own = plain(re.split(r"[,(/]", re.sub(r"^(Amt|Samtgemeinde|Verbandsgemeinde|VG|Verwaltungsgemeinschaft|Stadt|Gemeinde|Gemeindeverwaltung) ", "", row[8] or row[7]))[0].lower().strip())
        if certain and len(own) > 3 and (own in plain(site["title"].lower()) or (len(place) > 3 and place in plain(site["title"].lower()))):
            return {**site, "phone": None}
    # The official domain answers, but not to an automatic reader: its first page can be named, nothing more.
    if row[2] == 60 and KNOWN.get(row[6]):
        return {"url": f"https://{KNOWN[row[6]]}/", "phone": None, "unread": True}
    if own_domain and refused(sites.get(own_domain, {})):
        return {"url": f"https://www.{own_domain}/", "phone": None, "unread": True}
    return None


def district_of(row):
    name = row[7]
    return name if re.search(r"kreis|region|landkreis", name, re.I) else f"{row[4]} {name}"


def md(text):
    return re.sub(r"([\\\[\]*_<>|`])", r"\\\1", text)


def link(text, address):
    return f"[{md(text)}]({quote(address, safe=':/?&=%#+,;@!$~.-_').replace('@@', '%40%40')})"


def office(row, site, title):
    lines = [f"- **{md(title)}**", f"- Anschrift: {md(', '.join(filter(None, [row[9], f'{row[10]} {row[11]}'])))}"]
    if site and site["phone"]:
        lines.append(f"- Telefon: [{site['phone']}](tel:+49{number(site['phone'])[1:]})")
    mail = re.split(r"[\s;,]+", re.sub(r"\s*(\(at\)|\(@\))\s*", "@", (row[12] or "").strip()))[0]
    if re.fullmatch(r"[\w.+-]+@[\w.-]+\.\w+", mail):  # the list has a few entries that are no address
        lines.append(f"- E-Mail: [{mail}](mailto:{mail})")
    if site and "contact" in site:
        lines.append(f"- {link(site['contact'][0].capitalize(), site['contact'][1])} auf der Website")
    return lines


def page(own, union, district, state, sites):
    """own: the row of the municipality; union: the row of the body that does the work for it, if it has another address."""
    full = own[7]
    name = re.split(r"\s*,", full)[0].strip()
    town = KINDS.get(own[4], own[4])
    site, other = site_of(own, sites), union and site_of(union, sites)
    if other and site and other["url"] == site["url"]:
        other = None
    administration = own[8] or full
    alone = administration.split(",")[0] == name or name in administration
    lines = []
    for where, label in ((site, None if alone else administration), (other, union and union[8])):
        if not where:
            continue
        of = f" ({md(label)})" if label else ""
        lines.append(f"- **Website{of}:** {link(urlsplit(where['url']).netloc.removeprefix('www.'), where['url'])}")
        for key, text in (("law", "Ortsrecht und Satzungen"), ("gazette", "Amtsblatt oder Mitteilungsblatt"), ("notices", "Bekanntmachungen")):
            if key in where and not (key == "notices" and where.get("gazette", [0, 0])[1] == where[key][1]):
                lines.append(f"- **{text}{of}:** {link(*where[key])}")
    missing = []
    if not lines:
        missing = ["Die Website der Verwaltung konnten wir nicht sicher zuordnen oder nicht automatisch abrufen. Bitte fragen Sie bei der Verwaltung nach; die Kontaktdaten stehen unten.", ""]
    elif all("unread" in s for s in (site, other) if s):
        missing = ["Diese Website ließ sich von uns nicht automatisch lesen. Suchen Sie dort nach „Ortsrecht“ oder „Satzungen“, oder fragen Sie bei der Verwaltung nach.", ""]
    elif not any("law" in s for s in (site, other) if s):
        missing = ["Eine eigene Seite mit den Satzungen haben wir auf der Website nicht gefunden. Suchen Sie dort nach „Ortsrecht“ oder „Satzungen“, oder fragen Sie bei der Verwaltung nach.", ""]
    contact = office(own, site, administration if not alone else re.sub(r", (Stadt|M|St|GKSt)$", "", administration))
    if union:
        contact += ["", f"Die Gemeinde gehört außerdem zu dieser Verwaltung:", "", *office(union, other, union[8])]
    region = []
    if district is not None:
        where = site_of(district, sites)
        region = ["## Landkreis" if "Kreis" != district[4] else "## Kreis", "",
                  f"{name} gehört zu: " + (link(district_of(district), where["url"]) if where else district_of(district)) + "."
                  + (f" Amtsblatt des Kreises: {link(*where['gazette'])}." if where and "gazette" in where else ""), ""]
    read = max((s["read"] for s in (site, other) if s and "read" in s), default=None)
    fields = {
        "title": f"Ortsrecht {name}", "name": name, "official_name": full, "state": state, "district": district_of(district) if district is not None else "Kreisfreie Städte",
        "kind": town, "key": own[6], "population": own[14], "website": (site or other or {}).get("url"), "law_page": next((s["law"][1] for s in (site, other) if s and "law" in s), None),
        "source_name": LIST_NAME, "source_url": LIST, "source_retrieved_at": read or "2027-01-01", "generated_by": "pipeline/germany/municipalities.py",
    }
    people = f"{own[14]:,}".replace(",", ".") if own[14] else None
    return f"{slug(name)}-{own[6]}", "\n".join([
        "---", *(f"{k}: {json.dumps(v, ensure_ascii=False)}" for k, v in fields.items() if v is not None), "---",
        f"# Ortsrecht {name}", "",
        "Die Satzungen und Verordnungen dieser Gemeinde stehen hier noch nicht im Volltext. Die folgenden Links führen zu den Seiten der Verwaltung.", "",
        *([f"{name} ist zugleich ein Land. Sein Recht ist Landesrecht; siehe [Landesrecht {name}](/states/germany/{STATES[own[0]]}).", ""] if town == "Stadtstaat" else []),
        "## Offizielle Seiten", "", *lines, *([""] if lines else []), *missing,
        "## Wer hilft weiter?", "", *contact, "", *region,
        "## Was Ortsrecht regelt", "",
        "Gemeinden erlassen eigene Satzungen, zum Beispiel über Gebühren, Straßenreinigung, Friedhöfe oder Bebauungspläne. Daneben gilt das "
        f"[Recht des Landes](/states/germany/{STATES[own[0]]}) und das [Recht des Bundes](/laws/germany).", "",
        "## Angaben zur Gemeinde", "", f"- Amtlicher Name: {md(full)}", f"- Art: {town}", f"- Amtlicher Gemeindeschlüssel: {own[6]}",
        *([f"- Einwohner am 31.12.2024: {people}"] if people else []), "",
    ])


def main():
    source, *folder = sys.argv[1:]
    if folder:
        found = {}
        paths = sorted(Path(folder[0]).glob("*.json.gz"))
        with ProcessPoolExecutor() as pool:
            for path, site in zip(paths, pool.map(reduce_file, paths, chunksize=40)):
                found[path.name[:-8]] = site
        entries = rows(source)
        codes = collections.defaultdict(set)
        for r in entries:
            for name in (domain(r[12]), *guesses(r)):
                codes[name].add(str(r[10]))
        for name, site in found.items():  # keep only the postcodes that somebody asks for
            if "codes" in site:
                site["codes"] = {c: v for c, v in site["codes"].items() if c in codes[name]}
        FOUND.write_text("{\n" + ",\n".join(f"{json.dumps(k)}: {json.dumps(v, ensure_ascii=False)}" for k, v in found.items()) + "\n}\n", encoding="utf-8")
    sites = json.loads(FOUND.read_text(encoding="utf-8"))
    entries = rows(source)
    state = {r[0]: r[7].split(",")[0] for r in entries if r[2] == 10}
    districts = {r[5]: r for r in entries if r[2] == 40 and r[3] not in ("41", "42")}
    by = collections.defaultdict(list)
    for r in entries:
        if r[2] == 60:
            by[r[6]].append(r)
    OUT.mkdir(parents=True, exist_ok=True)
    for old in OUT.glob("*-*.md"):
        old.unlink()
    count = collections.Counter()
    for several in by.values():
        own, union = several[-1], several[0] if len(several) > 1 and several[0][8] != several[-1][8] else None
        ident, text = page(own, union, districts.get(own[5][:5]), state[own[0]], sites)
        (OUT / f"{ident}.md").write_text(text, encoding="utf-8", newline="\n")
        count["pages"] += 1
        for key in ("website: ", "law_page: ", "- Telefon", "- E-Mail", "- **Amtsblatt", "- **Bekanntmachungen"):
            count[key] += f"\n{key}" in text
    print(dict(count))


if __name__ == "__main__":
    main()
