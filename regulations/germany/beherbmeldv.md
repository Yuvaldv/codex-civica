---
title: "Verordnung über die elektronische Speicherung von Daten zur Einhaltung der besonderen Meldepflicht in Beherbergungsstätten (Beherbergungsmeldedatenverordnung - BeherbMeldV)"
long_title: "Verordnung über die elektronische Speicherung von Daten zur Einhaltung der besonderen Meldepflicht in Beherbergungsstätten"
short_title: "Beherbergungsmeldedatenverordnung"
abbreviation: "BeherbMeldV"
abbreviations: ["BeherbMeldV"]
kind: "Verordnung"
publication_date: "2020-06-05"
published_in: ["BGBl I 2020, 1218"]
amended: ["Geändert durch Art. 7 G v. 23.10.2024 I Nr. 323"]
text_from: "2020-06-18"
text_version: "consolidated"
source_name: "Gesetze im Internet (Bundesministerium der Justiz und für Verbraucherschutz)"
source_url: "https://www.gesetze-im-internet.de/beherbmeldv/"
source_retrieved_at: "2026-12-29"
generated_by: "pipeline/germany/convert.py"
---
# Verordnung über die elektronische Speicherung von Daten zur Einhaltung der besonderen Meldepflicht in Beherbergungsstätten (Beherbergungsmeldedatenverordnung - BeherbMeldV)

## Eingangsformel <span id="eingangsformel" />

- Auf Grund des [§ 56 Absatz 2](../../laws/germany/bmg.md#paragraf-56) des Bundesmeldegesetzes vom 3. Mai 2013 (BGBl. I S. 1084), der durch Artikel 1 Nummer 4 Buchstabe a des Gesetzes vom 22. November 2019 (BGBl. I S. 1746) eingefügt worden ist, verordnet das Bundesministerium des Innern, für Bau und Heimat:

## § 1 Anwendungsbereich <span id="paragraf-1" />

- Diese Verordnung regelt die Einzelheiten der elektronischen Speicherung und Bereitstellung der Daten von beherbergten ausländischen Personen in Beherbergungsstätten nach § 29 Absatz 5 und [§ 30 Absatz 4](../../laws/germany/bmg.md#paragraf-30) des Bundesmeldegesetzes durch die Leiter der Beherbergungsstätten oder der Einrichtungen nach [§ 29 Absatz 4](../../laws/germany/bmg.md#paragraf-29) des Bundesmeldegesetzes.

## § 2 Dateispezifische Anforderungen <span id="paragraf-2" />

- **(1)** Die in § 1 genannten Leiter der Beherbergungsstätten oder der Einrichtungen haben zu jeder beherbergten ausländischen Person nach [§ 29 Absatz 2](../../laws/germany/bmg.md#paragraf-29) des Bundesmeldegesetzes einen Datensatz vollständig am Tag der Ankunft zu speichern.
- **(2)** Die Daten sind als strukturierter maschinenlesbarer Datensatz im Dateiformat der Extensible Markup Language (XML) zu speichern. Die Daten sind im UNICODE-Zeichensatz UTF 8 zu codieren. Das Bundesministerium des Innern und für Heimat gibt die Struktur des XML-Dokumentes als XML-Schema-Definition (XSD) im Bundesanzeiger bekannt.
- **(3)** Die Datei ist nach dem Muster „JJJJMMTT\_BeherbMeldeschein\_Zaehler.xml“ zu benennen. Dabei ist einzusetzen:
  - **1.** bei „JJJJ“ das Jahr des ersten Beherbergungstags mit vier Ziffern,
  - **2.** bei „MM“ der Monat des ersten Beherbergungstags mit zwei Ziffern,
  - **3.** bei „TT“ der Kalendertag des ersten Beherbergungstags mit zwei Ziffern und
  - **4.** bei „Zaehler“ eine fortlaufende Nummerierung der Datensätze eines Tages beginnend mit der Zahl 1.
- **(4)** Die Datensätze sind sortiert in Ordnerstrukturen nach Jahren und Monaten wie in Absatz 3 Nummer 1 und 2 bestimmt zu speichern.
- **(5)** In jedem Datensatz sind die zu erhebenden Daten nach der Anlage zu dieser Verordnung zu speichern.
- **(6)** Landesrechtliche Vorgaben zur Ausführung des Bundesmeldegesetzes bleiben unberührt.

## § 3 Bereitstellung der Daten <span id="paragraf-3" />

- Verlangt eine nach [§ 30 Absatz 4 Satz 3](../../laws/germany/bmg.md#paragraf-30) des Bundesmeldegesetzes berechtigte Behörde gespeicherte Dateien, so hat der Leiter der Beherbergungsstätte oder der Einrichtung die Datensätze entsprechend den Anforderungen des § 2 zur Einsichtnahme bereitzustellen und eine Übertragung auf Datenträger oder Speichersysteme zu ermöglichen.

## § 4 Inkrafttreten <span id="paragraf-4" />

- Diese Verordnung tritt am Tag nach der Verkündung in Kraft.

## Anlage (zu § 2 Absatz 5) Bei der Speicherung der Daten im Datensatz zu verwendende Bezeichner <span id="anlage" />

- <small>(Fundstelle: BGBl. I 2020, 1219)</small>

<table><tbody><tr><td></td><td>Bezeichner</td><td>Erläuterung</td></tr><tr><td>1.</td><td>DatumAnkunft</td><td>Datum der Ankunft der beherbergten Person (JJJJMMTT)</td></tr><tr><td>2.</td><td>DatumAbreise</td><td>Datum der voraussichtlichen Abreise (JJJJMMTT)</td></tr><tr><td>3.</td><td>Familienname</td><td>vollständiger derzeitiger Familienname mit Namensbestandteilen, jeweils durch Leerzeichen getrennt</td></tr><tr><td>4.</td><td>Vornamen</td><td>sämtliche Vornamen, jeweils durch Leerzeichen getrennt</td></tr><tr><td>5.</td><td>Geburtsdatum</td><td>Geburtsdatum (JJJJMMTT)</td></tr><tr><td>6.</td><td>Staatsangehoerigkeiten</td><td>sämtliche Staatsangehörigkeiten</td></tr><tr><td>7.</td><td>Anschrift</td><td>bestehend aus<br/>a) Staat, in dem sich der Wohnort befindet<br/>b) Postleitzahl des Wohnorts<br/>c) Wohnortbezeichnung<br/>d) sofern vorhanden, Zusätze zum Wohnort<br/>e) Straßenbezeichnung<br/>f) Hausnummerziffern sowie gegebenenfalls zusätzlich Buchstaben oder Zusatzziffern<br/>g) sofern vorhanden, Ergänzungen zur Anschrift</td></tr><tr><td>8.</td><td>AnzahlAngehoerige</td><td>Anzahl der mitreisenden ausländischen Ehegatten, Lebenspartner und minderjährigen Kinder gemäß [§ 29 Absatz 2 Satz 2](../../laws/germany/bmg.md#paragraf-29) des Bundesmeldegesetzes</td></tr><tr><td>9.</td><td>AnzahlMitreisende</td><td>Anzahl der ausländischen Mitreisenden bei Reisegesellschaften gemäß [§ 29 Absatz 2 Satz 3](../../laws/germany/bmg.md#paragraf-29) des Bundesmeldegesetzes</td></tr><tr><td>10.</td><td>StaatsangehoerigkeitMitreisende</td><td>sämtliche Staatsangehörigkeiten der ausländischen Mitreisenden der Reisegesellschaften</td></tr><tr><td>11.</td><td>SeriennummerPass</td><td>Seriennummer des anerkannten und gültigen Passes oder Passersatzpapiers ausländischer Personen oder Angaben zu Abweichungen oder Nichtvorlage</td></tr><tr><td>12.</td><td>Zahlungszuordnungsnummer</td><td>bestehend aus der zweckgebunden Zuordnungsnummer des elektronischen Zahlungsvorganges (Token) und aus dem Namen des Zahlungsdienstleisters der Beherbergungsstätte, der den Token generiert</td></tr><tr><td>13.</td><td>Beherbergungsstaette</td><td>bestehend aus Namen und Anschrift der Beherbergungsstätte oder Einrichtung, die die Daten speichert</td></tr></tbody></table>

## Hinweise der Quelle <span id="hinweise-der-quelle" />

- <small>(+++ Textnachweis ab: 18.6.2020 +++)</small>
