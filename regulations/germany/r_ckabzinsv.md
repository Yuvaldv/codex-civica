---
title: "Verordnung über die Ermittlung und Bekanntgabe der Sätze zur Abzinsung von Rückstellungen (Rückstellungsabzinsungsverordnung - RückAbzinsV)"
long_title: "Verordnung über die Ermittlung und Bekanntgabe der Sätze zur Abzinsung von Rückstellungen"
short_title: "Rückstellungsabzinsungsverordnung"
abbreviation: "RückAbzinsV"
abbreviations: ["RückAbzinsV"]
kind: "Verordnung"
publication_date: "2009-11-18"
published_in: ["BGBl I 2009, 3790"]
amended: ["Zuletzt geändert durch Art. 9 G v. 11.3.2016 I 396"]
text_from: "2009-11-26"
text_version: "consolidated"
source_name: "Gesetze im Internet (Bundesministerium der Justiz und für Verbraucherschutz)"
source_url: "https://www.gesetze-im-internet.de/r_ckabzinsv/"
source_retrieved_at: "2026-12-29"
generated_by: "pipeline/germany/convert.py"
---
# Verordnung über die Ermittlung und Bekanntgabe der Sätze zur Abzinsung von Rückstellungen (Rückstellungsabzinsungsverordnung - RückAbzinsV)

## Eingangsformel <span id="eingangsformel" />

- Auf Grund des § 253 Absatz 2 Satz 4 und 5 des Handelsgesetzbuchs in der im Bundesgesetzblatt Teil III, Gliederungsnummer 4100-1, veröffentlichten bereinigten Fassung, der durch Artikel 1 Nummer 10 des Gesetzes vom 25. Mai 2009 (BGBl. I S. 1102) neu gefasst worden ist, verordnet das Bundesministerium der Justiz im Benehmen mit der Deutschen Bundesbank:

## § 1 Abzinsung von Rückstellungen <span id="paragraf-1" />

- Rückstellungen für Verpflichtungen gemäß [§ 253 Absatz 2 Satz 1 und 2](../../laws/germany/hgb.md#paragraf-253) des Handelsgesetzbuchs werden auf der Grundlage der Abzinsungszinssätze abgezinst, die von der Deutschen Bundesbank nach Maßgabe dieser Verordnung mit zwei Nachkommastellen ermittelt und bekannt gemacht werden. Die Zinssätze werden aus einer um einen Aufschlag erhöhten Null-Kupon-Euro-Zinsswapkurve ermittelt.

## § 2 Datengrundlage <span id="paragraf-2" />

- Die Null-Kupon-Euro-Zinsswapkurve wird auf der Grundlage von Euro-Festzins-Swapsätzen mit den Laufzeiten ein bis zehn Jahre, zwölf, 15, 20, 25, 30, 40 und 50 Jahre berechnet. Die verwendeten Zeitreihen sind veröffentlichte Vortagsendstände für aus einer Reihe von Swap-Anbietern zusammengesetzte beste Geldkurse mit Verzinsung auf der Basis von 30 zu 360 Zinsberechnungstagen. Die Swapsätze für die ganzjährigen Laufzeiten zwischen den genannten Laufzeiten werden interpoliert. Die Berechnung des Aufschlags erfolgt anhand eines breiten Rendite-Indexes für auf Euro lautende Unternehmensanleihen aller Laufzeiten mit einer hochklassigen Bonitätseinstufung. Die Daten können von internationalen Finanzdatenanbietern bezogen werden. Es ist ausreichend, die Daten nur eines Finanzdatenanbieters heranzuziehen.

## § 3 Berechnungsgrundlagen und deren Abkürzungen <span id="paragraf-3" />

- Die Zins-Swapsätze mit jährlicher Verzinsung werden wie folgt bezeichnet:

  <table><tbody><tr><td><i>S</i> <sub>t</sub> =</td><td>Festzins-Swapsatz mit Laufzeit <i>t</i> in Jahren,</td></tr><tr><td><i>N</i> <sub>t</sub> =</td><td>Null-Kupon-Swapsatz mit Laufzeit <i>t</i> und Zinszahlung erst am Laufzeitende,</td></tr><tr><td><i>T</i><sub>t 1,t 2</sub> =</td><td>impliziter Null-Kupon-Termin-Swapsatz mit Laufzeit von <i>t </i>1 bis <i>t </i>2.</td></tr></tbody></table>

## § 4 Umrechnung von Festzins-Swapsätzen in Null-Kupon-Swapsätze <span id="paragraf-4" />

- Die Null-Kupon-Swapsätze werden aus den Festzins-Swapsätzen mit Hilfe der Null-Kupon-Anleihen-Entbündelung (Bootstrapping) abgeleitet, und sind dadurch charakterisiert, dass die Fälligkeitstermine im Jahresabstand aufeinanderfolgen und mit den Kuponterminen zusammenfallen. Für den Gegenwartswert eines Festzins-Swaps mit Laufzeit <i>t</i> gilt:

  <table><tbody><tr><td><img src="/img/germany/r_ckabzinsv/bgbl1_2009_j3790-1_0010.gif" alt="Abbildung" /></td></tr></tbody></table>

  - Der Festzins-Swapsatz mit einer Laufzeit von einem Jahr entspricht dem Null-Kupon-Swapsatz mit einer einjährigen Laufzeit; <i>S</i><sub>1</sub> = <i>N</i><sub>1</sub>. Die weiteren ganzjährigen Null-Kupon-Swapsätze werden wie folgt schrittweise berechnet:

  <table><tbody><tr><td><img src="/img/germany/r_ckabzinsv/bgbl1_2009_j3790-1_0020.gif" alt="Abbildung" /></td></tr></tbody></table>

## § 5 Interpolation fehlender Laufzeiten <span id="paragraf-5" />

- **(1)** Der implizite Termin-Swapsatz aus Null-Kupon-Swapsätzen mit Laufzeitbeginn <i>t</i> über eine Laufzeit von einem Jahr (der Termin-Swapsatz zwischen <i>t</i> und <i>t</i> +1) wird wie folgt berechnet:

  <table><tbody><tr><td><img src="/img/germany/r_ckabzinsv/bgbl1_2009_j3790-1_0030.gif" alt="Abbildung" /></td></tr></tbody></table>

- **(2)** Für Laufzeiten über zehn Jahre werden nicht alle jährlichen Festzins-Swapsätze verwendet. Die dazwischenliegenden ganzjährigen Laufzeiten werden aus den verwendeten Laufzeiten zwölf, 15, 20, 25, 30, 40 und 50 Jahre abgeleitet. Für die Interpolation wird die Annahme getroffen, dass die Termin-Swapsätze für die dazwischenliegenden Laufzeiten konstant sind. Die fehlenden Null-Kupon-Swapsätze mit Laufzeit <i>t</i> 2 werden dann mit der nachstehenden Methode ermittelt. Der Gegenwartswert eines Festzins-Swaps mit Laufzeit <i>t</i> 3 stellt sich wie folgt dar, wobei S<sub>1</sub>, S<sub>2</sub>,…, S<sub>t 1</sub> und S<sub>t 3</sub> sowie N<sub>1</sub>, N<sub>2</sub>,…, N<sub>t 1</sub> bekannt sind, <i>t </i>1\< <i>t </i>2\< <i>t </i>3 und <i>t</i> 2 – <i>t</i> 1 ≥ 1 sind:

  <table><tbody><tr><td><img src="/img/germany/r_ckabzinsv/bgbl1_2009_j3790-1_0040.gif" alt="Abbildung" /></td></tr></tbody></table>

  - Annahmegemäß gilt:

  <table><tbody><tr><td><img src="/img/germany/r_ckabzinsv/bgbl1_2009_j3790-1_0050.gif" alt="Abbildung" /></td></tr></tbody></table>

  <table><tbody><tr><td><img src="/img/germany/r_ckabzinsv/bgbl1_2009_j3790-1_0060.gif" alt="Abbildung" /></td></tr></tbody></table>

  - Der Termin-Swapsatz (<i>T</i><sub>t 1,t 3</sub>) wird in der letzten Gleichung, da der Swapsatz mit Laufzeit <i>t</i> 3 (<i>S</i><sub>t 3</sub>) und die Null-Kupon-Swapsätze <i>N</i><sub>1</sub> bis <i>N</i><sub>t 1</sub> bekannt sind, mittels eines numerischen Verfahrens (Newton-Verfahren) berechnet. Danach wird der Null-Kupon-Swapsatz mit Laufzeit <i>t</i> 2 (<i>N</i><sub>t 2</sub>) durch das Einsetzen des Termin-Swapsatzes <i>T</i><sub>t 1,t 3</sub> in die folgende Gleichung bestimmt:

  <table><tbody><tr><td><img src="/img/germany/r_ckabzinsv/bgbl1_2009_j3790-1_0070.gif" alt="Abbildung" /></td></tr></tbody></table>

## § 6 Berechnung des Aufschlags <span id="paragraf-6" />

- Zur Berechnung des Aufschlags wird die Rendite des Unternehmensanleihenindexes über die vergangenen 84 Monatsendstände arithmetisch gemittelt. Weiterhin wird die durchschnittliche Laufzeit der im Index enthaltenen Anleihen über den gleichen Zeitraum berechnet. Für diese durchschnittliche Laufzeit wird der Null-Kupon-Swapsatz ermittelt (bei nicht ganzjährigen Laufzeiten durch lineare Interpolation), auch dieser aus dem arithmetischen Mittel der letzten 84 Monatsendstände der Swapsätze. Dann wird der Abstand zwischen der gemittelten Unternehmensanleihenrendite und dem laufzeitgleichen gemittelten Null-Kupon-Swapsatz berechnet. Dieser Abstand erhöht als Aufschlag die gemittelte Null-Kupon-Euro-Zinsswapkurve über deren gesamte Laufzeit. Dabei sind <i>U</i><sub>z</sub> die Rendite des Unternehmensanleihenindexes, <i>tz</i> die durchschnittliche Laufzeit der Anleihen des Indexes und <i>N</i><sub>tz</sub> der Null-Kupon-Swapsatz mit Laufzeit <i>t</i> zum Zeitpunkt <i>z</i>.Der Aufschlag (<i>A</i><sub>z</sub>) ergibt sich wie folgt:

  <table><tbody><tr><td><img src="/img/germany/r_ckabzinsv/bgbl1_2009_j3790-1_0080.gif" alt="Abbildung" /></td></tr></tbody></table>

  - Der Abzinsungszinssatz mit Laufzeit <i>t</i> zum Zeitpunkt <i>z</i> (<i>AS</i><sub>tz</sub>) ergibt sich dann als Summe vom jeweiligen gemittelten Null-Kupon-Swapsatz und dem für diesen Zeitpunkt einheitlichen Aufschlag:

  <table><tbody><tr><td><img src="/img/germany/r_ckabzinsv/bgbl1_2009_j3790-1_0090.gif" alt="Abbildung" /></td></tr></tbody></table>

## § 6a Berechnung des Aufschlags bei Rückstellungen für Altersversorgungsverpflichtungen <span id="paragraf-6a" />

- Für die Berechnung des Aufschlags bei Rückstellungen für Altersversorgungsverpflichtungen nach [§ 253 Absatz 2 Satz 1 und 2](../../laws/germany/hgb.md#paragraf-253) des Handelsgesetzbuchs treten bei der Anwendung des § 6 an die Stelle von 84 Monatsendständen 120 Monatsendstände.

## § 7 Bekanntgabe <span id="paragraf-7" />

- Auf Basis der Daten des letzten Handelstages des Monats veröffentlicht die Deutsche Bundesbank monatlich die Null-Kupon-Euro-Zinsswapsätze und die Abzinsungszinssätze für die ganzjährigen Laufzeiten von einem Jahr bis 50 Jahre auf ihrer Internetseite www.bundesbank.de.

## § 8 Inkrafttreten <span id="paragraf-8" />

- Diese Verordnung tritt am Tag nach der Verkündung in Kraft.

## § 8 Übergangsvorschrift zum Gesetz zur Umsetzung der Wohnimmobilienkreditrichtlinie und zur Änderung handelsrechtlicher Vorschriften <span id="paragraf-8-2" />

- § 6a in der Fassung des Gesetzes zur Umsetzung der Wohnimmobilienkreditrichtlinie und zur Änderung handelsrechtlicher Vorschriften vom 11. März 2016 (BGBl. I S. 396) ist erstmals auf die Berechnung des Aufschlags zum 17. März 2016 anzuwenden. Die Deutsche Bundesbank berechnet die Abzinsungszinssätze für Rückstellungen für Altersversorgungsverpflichtungen nach Maßgabe des § 6a in der ab dem 17. März 2016 geltenden Fassung auch rückwirkend auf Basis der Daten des jeweils letzten Handelstages des Monats ab einschließlich Januar 2015 und veröffentlicht die so berechneten Abzinsungszinssätze zusätzlich auf ihrer Internetseite.

## Hinweise der Quelle <span id="hinweise-der-quelle" />

- <small>(+++ Textnachweis ab: 26.11.2009 +++)</small>
