# Germany

Federal law from [Gesetze im Internet](https://www.gesetze-im-internet.de/), the site of the Federal Ministry of Justice and
the Federal Office of Justice: one XML file for each text (`gii-norm.dtd` 1.01). State and municipal law are not included.
Published, but search engines are told not to list it (`"ready": true, "noindex": true` in `site/src/countries/germany.json`).

## Running it

```
python pipeline/germany/convert.py --fetch            # download what changed (about 325 MB the first time)
python pipeline/germany/convert.py --all --dry-run    # test every text, write nothing (half a minute)
python pipeline/germany/convert.py --all              # write every page, and what is missing to data/germany/gaps.md
python pipeline/germany/convert.py --sample           # the texts of sample.txt
python pipeline/germany/tests/test_germany.py
```

Python's standard library is enough. Downloads go to `data/raw/germany`, which is not in the repository.

## Files

| File | Does |
| --- | --- |
| `fetch.py` | downloads; a text that left the official list is named, not deleted |
| `gii_parser.py` | XML → `Law` (`common/law_model.py`); markup it does not know stops that text |
| `kinds.py` | the collection and the kind of a text, from the word its own title uses |
| `validity.py` | the last day, only when the source states one for the whole text without a condition |
| `references.py` | links, only when the target is certain |
| `check.py` | reads the XML a second time and compares every word with the page |
| `convert.py` | runs all of it and writes pages and pictures |

Collections: `laws/germany` (Gesetze), `regulations/germany` (Rechtsverordnungen), `notices/germany` (all other texts:
Bekanntmachungen, Anordnungen, Erlasse, Verträge …). Pictures and PDF files: `site/static/img/germany/<id>/`.

## Rules

- The words are those of the source. A text whose page differs from it in one word or in their order is not written, and is listed.
- What is not a word of the law and comes from the site: the heading "Hinweise der Quelle", and "Abbildung" as the name of a picture.
- The notes of the source on the state of a text are kept word for word: `amended` (Stand, Neufassung), `not_included` (changes not
  in the text yet), `remarks`, `ending` (Aufhebung, Außerkrafttreten).
- `builddate` in the XML is the day the file was made, not the state of the text. It is not shown.
- Footnotes stand after their provision. Where the source prints them inside a table, their numbers stand there as links.
- A provision's own metadata name the part it belongs to ("Art 224"). That is not a heading, and the official site does not show it.
- Where the source has only the heading of a text, the page says so (`missing_text`).
- "nicht darstellbar" is a note of the source for characters or pictures it could not show; the page says so at the top.
- A jump in the numbers of paragraphs, such as (3) → (5), is reported by `convert.py`. In the texts looked at, the source has it too.

## Links

To another text only by its full name, which must belong to one text of the source, and to a provision that exists there.
Within a text only when the sentence names no other text. A link takes in what goes on from it with the same kind of unit
("§ 266 Absatz 1 Satz 3 oder Satz 4"); it leads to the whole provision. Left plain: "§§ 119, 120", annexes, tables, older versions
("in der am 1. Januar 2016 geltenden Fassung"), and targets in `notices`, whose addresses `text-pages.js` does not rewrite.

The site reads the links in a regulation's opening words ("Eingangsformel") to name those laws at its top, to list the
regulation on the pages of those laws, and for the filter by law (`site/scripts/countries/germany.js`). It says only that the
law is named there, not that it is the legal basis. Where a law could not be linked for certain, nothing is shown.

## Guidelines, agreement orders, treaties, and texts from the gazettes

These come from other sources. They need `pdfplumber` (`pip install pdfplumber`) and `pdftotext`:

```
python pipeline/germany/fetch_guidelines.py           # Verwaltungsvorschriften im Internet, with annexes and pictures
python pipeline/germany/guidelines.py                 # → guidelines/germany
python pipeline/germany/fetch_gazette.py --orders     # the list of the ministry of labour, and its notices in the Bundesanzeiger
python pipeline/germany/orders.py                     # → extension-orders/germany
python pipeline/germany/fetch_treaties.py --index     # Bundesgesetzblatt Teil II, 1951–2022, from OffeneGesetze.de
python pipeline/germany/treaties.py --list            # which entries hold a treaty; then fetch_treaties.py --issues 2015/35 …
python pipeline/germany/treaties.py --year 2015       # → treaties/germany; about two minutes for a year
python pipeline/germany/fetch_bgbl_index.py           # the titles of Teil II since 2023, from recht.bund.de
python pipeline/germany/recent_treaties.py            # → treaties/germany; --list names the issues for fetch_bgbl.py
python pipeline/germany/fetch_bgbl.py 1/2024/144 …    # issues since 2023, from recht.bund.de, 30 seconds apart
python pipeline/germany/gazette_texts.py              # after convert.py --all: fills pages that had only a heading
python pipeline/germany/scan_texts.py                 # after gazette_texts.py: the same from scans; pages not read yet cost money
python pipeline/germany/scan_treaties.py --year 1998 --read   # treaties before 1999: reads the scans (costs money), then without --read writes the pages
python pipeline/germany/missing.py                    # after them all: pages without a text say why and who can help; lists the treaties without a page
python pipeline/germany/gaps_more.py                  # last: what is missing → data/germany/gaps-more.md
python pipeline/germany/check_site.py                 # after "npm run build" in site/: links, leftover marks, noindex
```

- `gazette_pdf.py` reads a digital PDF: headings, items, tables with and without lines, footnotes, and with `columns=True` the two
  or three parallel columns of a treaty. It reads no scans; they are refused.
- `scan_pdf.py` turns what Google Vision read on a scanned page into the lines that `gazette_pdf.py` works with. The answers
  are kept in `data/ocr/germany` on the branch `ocr-germany` (copy the folder here), with the number of pages paid for; the limit for everything is 65,000 pages. The text layer of
  the PDF is a second reading: it replaces a word only if that word is known nowhere and the other is known and nearly the same.
  Pages made this way have `recognised: true`, and `uncertain` lists the words and numbers that nothing confirms.
- Every page is compared letter for letter with a second reading of the PDF by `pdftotext`. Hyphens and spaces are left out of
  that comparison, because words divided at the end of a line are joined. A text that differs is not written, and is listed.
- A treaty printed in several languages is shown in German. The page names the other languages (`other_languages`). If the gazette
  has no German wording, the page has what is printed.
- Titles that speak of the state of a treaty (Geltungsbereich, Inkrafttreten, Kündigung …) hold no treaty and are left out.
- Treaties since 2023: each PDF holds one text. `data/germany/treaty-gazette-since-2023.json` is the complete list of titles up to
  the end of 2026; copied to `data/raw/germany/bgbl/teil2.json`, `fetch_bgbl_index.py` goes on from there. For newer issues start it
  without that file: the newest stand first. The publisher's line ("Herausgeber: …") is not part of the text.
- PDF files hold Hindi, Arabic and similar scripts in the wrong order. A page with such words in its German wording is refused.
- These texts are as published on their day (`text_version: "as_enacted"`), and the page says so. The guidelines are as the portal has them.
- A page filled from a gazette names it: `wording_from`, `wording_source_name`, `wording_source_url`.
