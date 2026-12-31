#!/usr/bin/env python3
"""A page for each of the 16 states: where its law stands and who can help. The law itself is not here yet.

  python pipeline/germany/states.py

Portals and gazettes were looked up on 31.12.2026; the contacts are those that the page in `contact_page` names.
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "states" / "germany"
CHECKED = "2026-12-31"

HERE = ("Das Recht dieses Landes steht hier im Volltext: [Landesgesetze](/state-laws/germany), [Landesverordnungen](/state-regulations/germany), "
        "[Verwaltungsvorschriften](/state-guidelines/germany) und [Staatsverträge](/state-treaties/germany). Amtlich ist nur die Fassung im offiziellen Portal.")
UNREACHED = ("Die Gesetze dieses Landes stehen hier noch nicht im Volltext. Das offizielle Portal ließ sich von uns nicht automatisch abrufen. "
             "Dort finden Sie die Vorschriften des Landes.")
RESERVED = "Der Betreiber des offiziellen Portals behält sich Rechte an den Inhalten vor. Deshalb verlinken wir nur darauf."

GVBL = "Gesetz- und Verordnungsblatt"
# id: name, portal (name, address), gazette (name, address, remark) or None, office, address, telephone, e-mail, page that names them, note
STATES = {
    "baden-wuerttemberg": ("Baden-Württemberg", ("Landesrecht BW", "https://www.landesrecht-bw.de/"),
        ("Gesetzblatt für Baden-Württemberg", "https://www.baden-wuerttemberg.de/gesetzblatt/", "Ausgaben ab 2024"),
        "Staatsministerium Baden-Württemberg, Referat 16", "Richard-Wagner-Straße 15, 70184 Stuttgart", "0711 2153-0", None,
        "https://www.baden-wuerttemberg.de/de/service/gesetze-und-verordnungen/gesetzblatt", UNREACHED),
    "bayern": ("Bayern", ("BAYERN.RECHT", "https://www.gesetze-bayern.de/"),
        (GVBL, "https://www.verkuendung-bayern.de/", "Ausgaben ab 1945"),
        "Bayerische Staatskanzlei", "Franz-Josef-Strauß-Ring 1, 80539 München", "089 2165-0", "Bayern.Recht@stk.bayern.de",
        "https://www.gesetze-bayern.de/Content/Document/Impressum", HERE),
    "berlin": ("Berlin", ("Berliner Vorschriftensystem", "https://gesetze.berlin.de/"),
        (GVBL, "https://www.berlin.de/sen/justiz/service/gesetze-und-verordnungen/artikel.261829.php", None),
        "Senatsverwaltung für Justiz und Verbraucherschutz", "Salzburger Straße 21–25, 10825 Berlin", "030 9013-0", "poststelle@senjustv.berlin.de",
        "https://www.berlin.de/sen/justv/ueber-uns/impressum/", UNREACHED),
    "brandenburg": ("Brandenburg", ("BRAVORS", "https://bravors.brandenburg.de/"),
        (GVBL, "https://www.landesrecht.brandenburg.de/", None),
        "Redaktion der Landesrechtsdatenbank Brandenburg", None, "0331 866-0", "Bravors@mdjd.brandenburg.de",
        "https://bravors.brandenburg.de/de/kontakt", HERE),
    "bremen": ("Bremen", ("Transparenzportal Bremen", "https://www.transparenz.bremen.de/"),
        ("Gesetzblatt der Freien Hansestadt Bremen", "https://www.gesetzblatt.bremen.de/", None),
        "Senatskanzlei Bremen", "Am Markt 21, 28195 Bremen", "0421 361-6132", "office@sk.bremen.de",
        "https://www.service.bremen.de/dienststelle/dl-senatskanzlei-11001", UNREACHED),
    "hamburg": ("Hamburg", ("Landesrecht Hamburg", "https://www.landesrecht-hamburg.de/"),
        ("Hamburgisches Gesetz- und Verordnungsblatt", "https://www.luewu.de/gvbl/", None),
        "Behörde für Justiz und Verbraucherschutz", "Drehbahn 36, 20354 Hamburg", None, "poststelle@justiz.hamburg.de",
        "https://www.hamburg.de/politik-und-verwaltung/behoerden/bjv", UNREACHED),
    "hessen": ("Hessen", ("Hessenrecht", "https://www.rv.hessenrecht.hessen.de/"),
        (GVBL, "https://verkuendung.hessen.de/", "Ausgaben ab 2024"),
        "Hessisches Ministerium der Justiz und für den Rechtsstaat", "Luisenstraße 13, 65185 Wiesbaden", "0611 32-0", "poststelle@hmdj.hessen.de",
        "https://justizministerium.hessen.de/impressum", UNREACHED),
    "mecklenburg-vorpommern": ("Mecklenburg-Vorpommern", ("Landesrecht M-V", "https://www.landesrecht-mv.de/"),
        (GVBL, "https://www.regierung-mv.de/Landesregierung/jm/service_justizministerium/verkuendungsblaetter/gesetz-verordnungsblaetter/", None),
        "Ministerium für Justiz, Gleichstellung und Verbraucherschutz", "Puschkinstraße 19–21, 19055 Schwerin", "0385 588-0", "poststelle@jm.mv-regierung.de",
        "https://www.regierung-mv.de/Landesregierung/jm/justizministerium/Organigramm/", UNREACHED),
    "niedersachsen": ("Niedersachsen", ("NI-VORIS", "https://voris.wolterskluwer-online.de/"),
        ("Verkündungsblätter", "https://www.niedersachsen.de/politik_staat/gesetze_verordnungen_und_sonstige_vorschriften/aktuelle_verkundungsblatter/download-verkuendungsblaetter-108794.html", None),
        "Niedersächsische Staatskanzlei", "Planckstraße 2, 30169 Hannover", "0511 120-0", "poststelle@stk.niedersachsen.de",
        "https://www.stk.niedersachsen.de/startseite/service/adressen_wegbeschreibung/adressen-wegbeschreibungen-2430.html", RESERVED),
    "nordrhein-westfalen": ("Nordrhein-Westfalen", ("RECHT.NRW.DE", "https://recht.nrw.de/"),
        ("Verkündungsblätter", "https://recht.nrw.de/", "im selben Portal"),
        "Ministerium des Innern, Redaktion der Verkündungsblätter", "Friedrichstraße 62–80, 40217 Düsseldorf", "0211 871-01", "redaktion@im.nrw.de",
        "https://recht.nrw.de/kontakt-zur-redaktion-der-verkuendungsblaetter/", UNREACHED),
    "rheinland-pfalz": ("Rheinland-Pfalz", ("Landesrecht Rheinland-Pfalz", "https://landesrecht.rlp.de/"),
        (GVBL, "https://www.gvbl.rlp.de/", None),
        "Ministerium der Justiz Rheinland-Pfalz", "Ernst-Ludwig-Straße 3, 55116 Mainz", "06131 16-4800", "poststelle@jm.rlp.de",
        "https://justiz.rlp.de/ueber-uns/impressum", UNREACHED),
    "saarland": ("Saarland", ("Bürgerservice Rechtsinformation", "https://recht.saarland.de/"),
        ("Amtsblatt des Saarlandes", "https://www.amtsblatt.saarland.de/", None),
        "Ministerium der Justiz", "Franz-Josef-Röder-Straße 17, 66119 Saarbrücken", "0681 501-00", "poststelle@justiz.saarland.de",
        "https://www.saarland.de/mdj/DE/services/impressum", UNREACHED),
    "sachsen": ("Sachsen", ("REVOSax", "https://www.revosax.sachsen.de/"), None,
        "Sächsische Staatskanzlei", "01095 Dresden", "0351 564-0", "info@sk.sachsen.de",
        "https://www.revosax.sachsen.de/impressum", HERE),
    "sachsen-anhalt": ("Sachsen-Anhalt", ("Landesrecht Sachsen-Anhalt", "https://www.landesrecht.sachsen-anhalt.de/"), None,
        "Ministerium für Justiz und Verbraucherschutz", "Domplatz 2–4, 39104 Magdeburg", "0391 567-01", "mj.poststelle@sachsen-anhalt.de",
        "https://mj.sachsen-anhalt.de/ministerium/page/kontakt-und-anfahrt-1", UNREACHED),
    "schleswig-holstein": ("Schleswig-Holstein", ("Landesrecht Schleswig-Holstein", "https://www.gesetze-rechtsprechung.sh.juris.de/"),
        (GVBL, "https://verkuendungsportal.schleswig-holstein.de/", None),
        "Ministerium für Inneres, Kommunales, Wohnen und Sport, Redaktion des Gesetz- und Verordnungsblattes", "Düsternbrooker Weg 92, 24105 Kiel", "0431 988-0", "gvobl@im.landsh.de",
        "https://verkuendungsportal.schleswig-holstein.de/home/servicemeta/impressum", UNREACHED),
    "thueringen": ("Thüringen", ("Landesrecht Thüringen", "https://landesrecht.thueringen.de/"),
        (GVBL, "https://parldok.thueringer-landtag.de/", "in der Parlamentsdokumentation des Landtags"),
        "Thüringer Ministerium für Justiz, Migration und Verbraucherschutz", "Werner-Seelenbinder-Straße 5, 99096 Erfurt", "0361 57 3511-000", "poststelle@tmjmv.thueringen.de",
        "https://justiz.thueringen.de/ministerium/kontakt", UNREACHED),
}
CITIES = {"berlin", "bremen", "hamburg"}


def page(ident: str) -> str:
    name, (portal, address), gazette, office, street, phone, mail, contact_page, note = STATES[ident]
    fields = {
        "title": f"Landesrecht {name}", "state": name, "kind": "Stadtstaat" if ident in CITIES else "Flächenland",
        "source_name": portal, "source_url": address, "source_retrieved_at": CHECKED, "contact_url": contact_page,
        "generated_by": "pipeline/germany/states.py",
    }
    official = [f"- **Geltende Fassung:** [{portal}]({address})"]
    if gazette:
        official.append(f"- **Verkündungsblatt:** [{gazette[0]}]({gazette[1]})" + (f", {gazette[2]}" if gazette[2] else ""))
    else:
        official.append("- **Verkündungsblatt:** Eine frei zugängliche Ausgabe im Internet haben wir noch nicht gefunden.")
    contact = [f"- **{office}**"]
    if street:
        contact.append(f"- Anschrift: {street}")
    if phone:
        contact.append(f"- Telefon: [{phone}](tel:+49{''.join(c for c in phone if c.isdigit())[1:]})")
    if mail:
        contact.append(f"- E-Mail: [{mail}](mailto:{mail})")
    contact.append(f"- Quelle der Kontaktdaten: [{contact_page.split('/')[2]}]({contact_page})")
    return "\n".join([
        "---", *(f"{k}: {json.dumps(v, ensure_ascii=False)}" for k, v in fields.items()), "---",
        f"# {fields['title']}", "", note, "",
        "## Offizielle Quellen", "", *official, "",
        "Im Portal stehen die Vorschriften mit eingearbeiteten Änderungen. Im Verkündungsblatt werden neue Gesetze und Änderungen zuerst veröffentlicht.", "",
        "## Was Landesrecht regelt", "",
        "Die Länder haben eigene Gesetze, zum Beispiel für Schulen, Polizei, Bauen und Kommunen. "
        "Das Recht des Bundes gilt daneben in allen Ländern: [Gesetze](/laws/germany) und [Rechtsverordnungen](/regulations/germany).", "",
        "## Wer hilft weiter?", "", *contact, "",
    ])


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for ident in STATES:
        (OUT / f"{ident}.md").write_text(page(ident), encoding="utf-8", newline="\n")
    print(len(STATES), "pages")


if __name__ == "__main__":
    main()
