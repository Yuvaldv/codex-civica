# Germany: where the work stands (31 December 2026)

**Nothing is published.** The branch waits for the owner's yes before it goes to `main`.

## Done
- All approved scans are read: 59,632 pages of the limit of 65,000 (about $89). The answers are on the branch `ocr-germany`.
- The issues of which the usual source has only the supplement come from the archive of the publisher (`archive.py`).
- Everything that is missing has a page with the reason, the original and who can help (`missing.py`).
- The numbers of what is there and what is missing: `gaps-more.md` and `gaps.md`.

## What is missing, and why
- About 40 treaties whose file in the archive leaves out the last page, because the next notice begins on it (`CUT` in `archive.py`).
  They are not shown in part. Another official source would have to have the page.
- About 11 treaties of which a page is missing in the only official file.
- The other treaties did not pass a check: mostly columns or tables that cannot be put in order with certainty.
- 10 laws, 79 regulations and 9 notices have only a heading, because the official source has only that (`gaps.md`):
  - Laws `zpabkag` and `wastrabgg`, regulations `rhistabkfindv`, `rhistvtrswedv` and `rhistabkitadv`: scans are on Wikimedia Commons only,
    whose server refused our program. The owner decided against using Wikimedia; the pages stay without a text.
  - The other 8 laws and 5 regulations stand in regional gazettes of 1946 to 1949 (Bremen, Württemberg-Baden, Baden and others) of which no free
    digital edition was found; `baasaareinfdv` (1961) and about 70 `luftvodv_*` stand in the printed Bundesanzeiger, which is not online.
  - `zt_1986` is an annex to the customs tariff of 1986 that was changed many times since; its page links to the original.
- 17 texts were found and added: four of Hesse and eight of the Reich Law Gazette from scans (`scan_texts.py`), and five waterway regulations of ELWIS (`elwis.py`).

## Known faults in the pages on this branch
- `laws/germany/wobau_ndg_1965.md`: do not write it again with `scan_texts.py` without comparing; the committed page is in better order in one place.
- `bgbl2-2022-24-20` (anti-doping list): three lines at the end of the alphabetical index run across the columns.
- `bgbl2-1997-38-7`: 845 uncertain places, because its PDF has no text layer to compare with.
- About 200 treaties that are printed in several languages still have some lines in English or French; nothing German is lost by that.
- `regulations/germany/elektrostoffv.md` has the head of a page in its text. It stands so in the source of the government.

- Seven treaties have the head of a page once or twice in the text, misread in a way no rule catches: `bgbl2-1952-4-1`, `-1960-13-1`,
  `-1987-3-11`, `-1990-3-4`, `-1990-44-2`, `-1991-34-14`, `-1996-41-15`.

## Last checks (31 December 2026)
Tests, full build and `check_site.py` passed: 532,159 links, none broken, every German page noindex. 245 pages were opened at 1280 and 375 pixels.
The 17 texts added last were opened at both widths too. `site/scripts/quote-head.js` (shared) now leaves out noindex pages when it looks for pages
that are too long for search engines: six German pages are, and would have stopped the build.

## Next steps
1. The owner decides about publishing.
2. State laws of all 16 states: see below. Then municipal laws.

Of the other 8 laws and 76 regulations without a text, 11 appear to be scanned on sites that refuse programs (31.12.2026): www.transparenz.bremen.de
and digital.blb-karlsruhe.de (403), www.archivportal-d.de and portal.dnb.de (a page against bots). A person can download them in a browser.
A search result says that Bremen's portal shows its law of 1947 (`nsahndgg_br`) as ended in 1971; not checked.

## State laws: sources (31.12.2026)
| State | Portal | From here | Terms |
| --- | --- | --- | --- |
| Bavaria | www.gesetze-bayern.de, XML for every text | works; 2,343 texts | every use of the texts allowed, commercial too; the database right is reserved |
| Saxony | www.revosax.sachsen.de, HTML, sitemap | works; all 6,475 addresses read, 3,704 texts on the site | no terms of use found |
| Brandenburg | bravors.brandenburg.de, HTML | works; asks for 20 seconds between requests | no terms of use found |
| Lower Saxony | voris.wolterskluwer-online.de | opens, not used | publisher forbids copying for commercial text and data mining, claims copyright |
| Bremen | www.transparenz.bremen.de | refused (403) | not read |
| the other 11 | juris portals and recht.nrw.de | allowed by our network, but the connection is cut before any answer; the cause is not known | not read |

A page for each state (`states/germany`, written by `pipeline/germany/states.py`): portal, gazette, contact and why the law is not here. The owner
wants links for the states whose portal cannot be read or reserves rights. The gazettes and contacts come from official pages, most of them read
through a web search only. No free gazette found for Saxony and Saxony-Anhalt.

Converted, every letter compared with the source (`states_convert.py`; what is left out and why: `states-gaps.md`):

| | Laws | Regulations | Treaties | Guidelines |
| --- | --- | --- | --- | --- |
| Bavaria | 241 | 491 | 208 | 1,345 |
| Saxony | 782 | 1,292 | 94 | 1,519 |
| Brandenburg | 336 | 644 | 55 | 619 |

All three complete, 1.1.2027. Left out: Bavaria 58 out of force. Saxony 2,087 entries without a text of their own (parts of other acts), 402 out of
force, 299 that only change or correct other acts. Brandenburg 51 whose page says "Kein Text vorhanden", 7 out of force.
75 texts of Bavaria and Saxony and 7 of Brandenburg ended on 31.12.2026: read again at the source on 1.1.2027, none was extended. To refresh, fetch
the lists of the portals again: Brandenburg takes an ended text off its list and writes "Außer Kraft getreten am" on its page.

## A page for each municipality (1.1.2027)

10,749 pages in `municipal/germany`, like those of the 13 states: no law yet, but links and contacts. Made by `pipeline/germany/municipal_fetch.py`
(reads each official website: a few pages, one a second, as robots.txt allows) and `municipalities.py` (keeps only what is certain).

- Name, address, e-mail, population: the "Anschriftenverzeichnis" of the statistical offices (31.1.2026), free to use. It lacks telephones and websites.
- A website counts if it shows the postcode of the official address, or if the title of the site at the official e-mail domain names the place.
  An address that was only guessed has to show postcode and street. Links are taken by their words ("Ortsrecht", "Satzungen", "Amtsblatt").
- Found: 9,976 websites, 8,281 links to the local law, 8,267 telephones. Not found: 773 pages say that no website could be matched for certain;
  197 link only to the first page, because the site refuses automatic readers or did not answer. Nobody has checked every link by hand.
- What was read is in `municipal-sites.json`. To renew: new list, new reading, then `municipalities.py <list> <folder>`.

## Municipal law: survey of 1.1.2027, on hold

The owner wants every city, town and municipality, and paused this until the week of 4.1.2027. Nothing is converted.

- List of all: "Anschriftenverzeichnis" of destatis.de (xlsx, sheet Anschriften_31_01_2026): about 10,750 municipalities with population and e-mail, whose
  domain usually shows the website: about 5,200 domains. Rows repeat: count by the eight-digit key (AGS).
- No shared database found. Each place publishes its own, mostly PDF. Web searches only, so one may exist.
- Opened: Munich (about 350 entries, web pages and PDF), Cologne, Stuttgart, Düsseldorf, Leipzig, Dortmund, Dresden (about 220), Hanover, Nuremberg, Münster, Wiesbaden,
  Saarbrücken, Heidelberg (about 260; robots.txt asks for 30 s), Heilbronn. Dresden asks for 5 s. Frankfurt answered 403 for a guessed address; Freiburg's
  address was wrong (404). Terms of use not read yet.
- Suggested order: about 80 cities over 100,000 people, then places over 20,000, then the rest.
- Before the rest: the site must be built differently (several hundred thousand texts expected; the build already needs most of 16 GB; the network
  allows all public websites since 1.1.2027).
