# Israel pipeline: consolidated laws

Replaces the PDF + OCR + Gemini pipeline (`PIPELINE.md`), which converts the original enacting
bill and therefore misses every later amendment.

```
Hebrew Wikisource "מקור:" pages   Knesset OData register
        │ israel/wikisource.py            │ israel/knesset.py
        ▼                                 ▼
   israel/openlaw_parser.py ──► pending amendments
        ▼
   israel/validate.py   (an error blocks the law; its old page stays)
        ▼
   data/laws/israel/<id>.json    canonical structured text (common/law_model.py)
        ▼
   laws/israel/<id>.md           rendered by common/law_markdown.py
```

```bash
python pipeline/israel/convert.py --law-id 2000037          # one law (repeatable)
python pipeline/israel/convert.py --law-id 2000003          # not on the site yet: adds it
python pipeline/israel/convert.py --all --dry-run           # test every law, write nothing
python pipeline/israel/convert.py --law-id 2000037 --offline  # re-render from cached downloads
python pipeline/israel/tests/test_openlaw.py
```

Standard library only: no API key, no LLM. The same downloads always give the same files.

## Source

[ספר החוקים הפתוח](https://he.wikisource.org/wiki/ויקיטקסט:ספר_החוקים_הפתוח), a project of Wikimedia
Israel and the Public Knowledge Workshop (הסדנא לידע ציבורי). Licence **CC BY-SA 4.0**: each page credits
the source and revision and is distributed under the same licence. It is not an official text; the
binding text is the one published in Reshumot.

Pages are matched by the Knesset law id inside the source page, never by title.

## What is checked

- **Nothing lost or added.** The words of the source are extracted a second time by separate code and
  must equal the words in the JSON, and all of them must appear in the Markdown.
- **Unknown markup is refused**, not skipped.
- **Freshness.** Amendments in the Knesset register that are newer than everything the text cites are
  listed on the page. Bills are matched by year and gazette page, so this can miss a gap; older
  mismatches are not reported because omnibus bills are cited by a different page in each system.
- **Links** are made only when the target is known. Otherwise the text stays plain. A reference whose
  year differs from the target's (a predecessor, another annual law) is not linked, and neither is a
  name that two laws share.
  A reference leads to the provision itself (`section-7_ב_1` for 7(ב)(1)), or to the closest one around it if there
  is none. A range or a list in one link ("5 עד 7") leads to the first. References to a chapter or schedule go through
  `parts.py`. "סעיף קטן (א)" and "פרק זה" are not linked: the reader is already there.

Names, dates and subjects come from the Knesset register. Ministry names do not: the Knesset publishes
only IDs, so `site/scripts/countries/israel.js` infers the names and leaves unclear IDs out.

Whether the source's editors consolidated an amendment correctly is checked by `amendments.py`, see below.

## Status

1,073 laws are converted. Merged table cells are kept in the JSON as `spans`
and rendered as an HTML table; a table whose merged cells do not add up is refused. Pictures are linked.
Subpages of the source (drafts, variants) are never used.

The register marks a law "in force" from the day it is published. If it starts later, the page gets
`in_force_from`, plus `in_force_partly` when some sections start on another day, and the site shows it as not
yet in force. Provisions that start later are found by the source's own notes, see `site/scripts/future-notes.js`.

Of 1,085 laws the register lists as in force (2026-12-23), 14 have no source page, and get a page that says so (see Missing texts). Laws the register calls
repealed or expired are left out. A few it still calls in force are over by their own text: `ENDED` in
`knesset.py` lists them, and their pages say so (`expired_on`).

## The editor's remarks on the wording

Notes such as `[במקור: מושל המחוז]`, `[צ"ל: פרק ב']` or `[כך נכתב במקור.]` interrupt the reading. The pages leave
them out of the text. In the files of regulations and bylaws they are a list at the end, which the site shows folded in
the box below the text; each has a link to its section and the words
beside it; laws do not, as their pages already have the comparison with the official files
(`common/asides.py`; `israel/remarks.py` says which notes these are). The JSON keeps them in their place. Other notes,
on validity, updated sums or orders made under a provision, stay in the text.

## Missing texts

`pipeline/israel/missing.py` writes a page for each law, regulation, bylaw, treaty and extension order that is known and has no text here:
what is missing, why, and what a reader can do (whom to ask, where to look). Run it after the scripts of these collections. The pages
have `missing_text: true`: the site labels them נוסח חסר, and keeps them from search engines, from the sitemap and
from the search inside texts. 1 law, 2 bylaws, 173 treaties and 19 extension orders (2026-12-30).
The Knesset's files of the laws are in `data/missing/israel-laws.json`. Eleven laws without a consolidated text show the
text as published (`text_version: as_enacted`, labelled נוסח מקורי): `data/missing/laws/<id>.md` holds the texts, read from
the official files and compared with them by eye, and `pipeline/israel/original_laws.py` makes the pages; run it before
`missing.py`. `booklet.py` makes the first draft of such a text from the reading of a scan. The tables of the two budget
laws are not on their pages, only a link to the file. For treaties and extension
orders the reason comes from `without-text.json`, which their scripts write, and `WHY` in `missing.py` puts it in plain words.

## Adding a country

Write a fetcher and a parser that return a `Law` (`common/law_model.py`). The JSON format and the
Markdown renderer are shared; the caller passes labels in its own language. The UK pipeline still has
its own model (`uk/ir.py`) and has not been moved yet. Stages and the publishing switch:
[`ADDING_A_COUNTRY.md`](ADDING_A_COUNTRY.md).

## Regulations

`pipeline/israel/regulations.py` converts regulations, orders and rules with the same parser and checks:
`--title`, `--titles-file` or `--all`. Pages go to `regulations/israel/<Wikisource page id>.md`. As with the
bylaws there is no JSON copy. The source has 4,956 titles that are not laws (2026-12-23), and 4,942 are on the
site. About 14 of the others are guidelines or lists of links and not legislation; 8 have a table with
inconsistent merged cells or another slip in the source (see Missing texts).

- **Enabling laws** come from the opening words, up to the approvals, and otherwise from the register
  (`KNS_SecLawAuthorizingLaw`, OData v4). If neither gives a law on the site, none is shown.
- **Validity**: no register field says what is in force, so no page claims it. `repealed` comes from the
  register, `expired` only from a stated last day or an editor's note about the whole text.
- **Formulas** (TeX) become one line of text, `tex.py`; an unknown command stops the conversion.
- **The official gazette.** `gazette_booklet` is the number of the booklet (קובץ התקנות) in the Knesset register: 3,428
  pages have one. The page links to that booklet in the Ministry of Justice's search, at the end and beside each
  form that the source names and leaves out (`linkForms` in `site/scripts/countries/israel.js`). The booklet has the original
  text, without later amendments; a form that was added or replaced later is in another booklet.
- **Slips of the source**, such as an unclosed bracket or a tag inside a tag, are mended in `openlaw_parser._tidy`.
- Laws and regulations link to each other's pages. After a change of anchors convert the laws first, then
  the regulations; for new regulations, the regulations first (`--all --offline`).

## Two wordings of one section

A section that changes from a given day stands twice, as today and as from that day. The source notes the day only at the second;
`remarks.mark_versions` adds at the first until when it applies (36 sections, 2026-12-30).

## Official publications

At the bottom of every law and regulation stands the list of its official publications, the original first and its
amendments under it (`render_body(nest_history=True)`; flat where the first one is not the law itself). A law links to
the Knesset's files. A publication that only has a booklet number links to the search of the official gazette, limited
to the booklet and its years (`gazette.py`). A publication without either stands without a link.

At the very bottom each law also links to its page on the Knesset's site and to the gazette's search for its name in the
tables of contents of ספר החוקים. `gazette_search.js` tried the names beforehand (`data/gazette/israel.json`); a law
that the search does not find has no link there: the search form alone would open empty, so no page links to it.

**The original file.** Every page with an official file ends with a box, הקובץ המקורי, that has a red PDF or a blue Word icon by the
kind of the file (`filesOf` in `site/scripts/countries/israel.js`): the file itself for treaties (`source_files` when there
are several), extension orders and texts as published; for regulations and bylaws the booklet of the first publication in the
list; for bylaws of the ministry also its list of the subject, since its Word files have no address that opens. A regulation with no such booklet (133)
links to another file or a filled search from its list, and to its page in ספר החוקים הפתוח, called מקור הנוסח. Laws have the icons
in their list of publications. `gazette.link_citations` links the booklets that the bylaws cite; those of the 390 that the
online archive lacks stand without a link.

**Addresses.** All 7,949 files of the Knesset that the pages link to were opened on 2026-12-30. Nine did not exist, by slips in the
source; `_MISNAMED` in `openlaw_parser.py` puts the file of the Knesset's register in their place.

**Booklets of קובץ התקנות and ילקוט הפרסומים.** `data/gazette/booklets.json` holds the address of the PDF, on the ministry's
own site, of about 12,100 booklets that the pages cite, חיקוקי שלטון מקומי included, taken from the gazette's index (2026-12-29).
`pipeline/israel/gazette.py` puts these addresses in the pages. The rest keep a link to a search: booklets that the index
does not list, citations with a year that does not fit the number, and 24 numbers whose file in the index is the next
booklet. The number printed in the file was compared with the citation wherever the file has a text layer.
We host no copies.

## Cross-check with the official files

```
python3 pipeline/israel/official.py       # text of every official file of the Knesset -> data/raw/israel/official/
python3 pipeline/israel/crosscheck.py     # ~5 minutes; writes data/crosscheck/israel.json, which the site reads
```

Every word of a law is looked for, in its place, in the files of the law and its amendments. The page shows the result:

| Label | Meaning |
|---|---|
| הוצלב מול מקור רשמי | every publication has a file, and every word was found |
| נמצא הבדל | words or numbers that are not as in the files; the page lists them |
| הוצלב חלקית | nothing differs, but some publications have no file |
| לא הוצלב | no file at all |

A slip that a person has checked against the official file is mended through `data/corrections/israel.json`, which
`convert.py` applies to the text of the source and which names the file.

Regulations are compared with their booklets in the same way (`crosscheck_regulations.py`, ~7 minutes; it needs the texts of
the booklets in `data/raw/israel/gazette/text` and writes `data/crosscheck/israel-regulations.json`: publications, those
without a readable text, open places). The hidden text of 423 booklets was missing or unreadable; they were read with Google Vision (`data/ocr/israel/gazette` on the branch `ocr`). Vision errs too: compare a finding with the image of the page. The list of dangerous materials (335081) is too long for the comparison and is left out. Their pages never say "נמצא הבדל": the hidden text of a scanned booklet is often itself
wrong. Of twelve numbers that differed inside the very same sentence, the printed page agreed with ours in eleven.
A slip of ours that was read in its sentence and confirmed by the booklet goes into `data/corrections/israel-regulations.json`,
in the form of `israel.json`; `regulations.py` applies it before it reads the text.

`data/crosscheck/israel-rebuilt.json` lists laws that were put together anew from the original and every amendment, read
with `digital.py`, and compared with the page (first twenty: 2026-12-29); their page says so. The drafts and the steps are
on the branch `rebuilt-laws`.

A finding is never corrected by the script: it can be a mistake of the text, of the scan, or an amendment made in
another law. The check finds words that were not published. It cannot see an amendment that the text left out.
That is what `amendments.py` is for.

`amendments.py` reads every digital file of an amendment (from the 16th Knesset on), takes the words it puts in and takes
out, and looks for them in the law. It prints the places nobody has read; `--accept` marks them as read in
`data/crosscheck/israel-amendments.json`. Run it in the monthly update, after `convert.py`. Most places are no fault:
temporary provisions, amendments that were changed before they took effect. First full reading, 2026-12-30: 2,643 files,
about 25,000 changes, and 22 laws where an amendment was really missing; they were mended through
`data/corrections/israel.json`. Not covered: amendments before the 16th Knesset (scans; only their citation was compared
with the register), and 144 entries of the register that have no dated bill or no page number.

## Orders published as files

`import_orders.py --fetch` makes four pages in `regulations/israel/` from the ministries' own files: the free import
order (2014) and the personal import order (2019), read from PDF, and two short orders whose text stands in the script.
The last run compares each page with its file, letter for letter or word for word, and writes nothing that differs. No
official consolidated text of these orders exists, so the pages carry `text_version: as_enacted` and a warning at the
top. gov.il gives the list of files only to its own page, so `gov_page.js` opens the page in a browser.

## Municipal bylaws

`pipeline/israel/municipal.py` converts the bylaws (חוקי עזר) of the Interior Ministry's database, from the
`.docx` copies kept by over.org.il. `--fetch` downloads what is missing from `data/raw/israel/municipal/`,
`--dry-run` only counts. Pages go to `municipal/israel/<document id>.md`. There is no JSON copy: it would
double the size of the repository, and the pages can be made again from the `.docx` files.

Of 7,791 listed bylaws, 1,287 rows are marked repealed and left out, and 218 are listed twice (same authority and
title; the last updated is kept). 6,217 are on the site from these files. The others: 48 have no `.docx` (the archive's download of
one subject, איכות הסביבה, stopped midway), 18 files hold another bylaw than the one listed, and one is a screenshot.
Most come from the gazette or from a file downloaded by hand (below); 2 are still missing: 13000 (Elkana) and 13217 (Beit Arye).
The ministry's own site has the same wrong files for them (downloaded 2026-12-30), and neither town's site has its bylaw. The NYU
Faculty Digital Archive (archive.nyu.edu) has scans of the ministry's files on them, not checked yet: handles 2451/66143, 66939.
15102 is listed as a bylaw of מודיעין עילית on signs (2022), but its file is the town's bylaw on products from animals, which
replaced 13239 and is not in the list; it is on the site under its own name. No trace of a 2022 bylaw on signs was found.
The Ministry of Justice's own online archive lacks some 390 booklets of חיקוקי שלטון מקומי: 96–195 (10.1981–9.1983), 290–435
(1985–1990), and most of 466–563 and 642–679. A file often has another name
than the list, such as the town's own instead of "אימוץ חוק עזר לדוגמה". `data/missing/municipal-names.json` names the files
that were read and are the listed bylaw all the same, and the rows that list a bylaw twice. `data/missing/municipal-texts/`
holds short texts typed from an official page; `municipal_gazette.py` makes their pages. A picture, a diagram or
a drawn formula is replaced by a note that says so.

- **Bylaws that the ministry's list lacks**: the list lags behind the gazette (2026-12-30: 116 bylaws of 2025–2026 were not in it), so the
  booklets have to be checked in every update. Every bylaw named in the booklets of קובץ התקנות (1949–2026) was compared with the
  list and with the site. 120 are in `data/missing/municipal-new.json` and `municipal_gazette.py` makes their pages, numbered
  <booklet>-<page>; once the ministry lists one, the script says so and leaves it out: delete the old page. Four more, of Elkana,
  were typed from the council's site (`municipal-texts/3560-*.md`): bylaws of Judea and Samaria are not printed in the booklets.
  `data/missing/bylaws-gaps.json` names 670 older ones that are not on the site. No repeal was found for them, but
  they were not checked: many were probably repealed or replaced. Not covered: some 390 booklets that the online archive lacks. Left
  out: old local taxes, amendments, unions of towns, and towns that no longer exist. The search for missing bylaws is closed by
  decision of the owner (2026-12-30): the list is kept, and nothing more is to be done about it, 13000 and 13217 included.
- **Replaced bylaws**: where a bylaw on the site says that an older one is ended (בטל), the page of the older one gets a notice and a link
  (`replaced_by`). It isn't marked repealed: only the ministry's list decides that.
- **From the gazette**: `pipeline/israel/municipal_gazette.py` writes 46 from their booklets (קובץ התקנות, חיקוקי
  שלטון מקומי), named in `data/missing/municipal.json`. The pages carry `text_version: as_enacted`, and link to later
  booklets with an amendment or a bylaw of the same name (looked for in the lists of contents of the 1,339 booklets, 2026-12-29).
  The schedules are tables and forms, and stay in the PDF. `glyphs.py` reads the letters by their shape, because
  the character tables of some of these files are wrong. Run it after `municipal.py` and before `missing.py`.
- **Automatic numbers** are not in a file's text. LibreOffice (`soffice`) works them out, and is used only for the
  files that have them; every paragraph must then be found in its output, in order.
- **Checks**: every word of the file is on the page, and no other. `docx_bylaw.mend` only puts back brackets
  and hyphens that old Word files store in display order.
- **Validity**: the database marks repealed bylaws only, and is known to be incomplete. Pages say it was not checked.
  A repealed bylaw often has two rows, an old one without the mark and a new one with it. `repeal_note` carries the
  mark and the booklet over to the page of the old row (616 pages, `repealed: true`). It does not if the bylaw was
  published again after that day or its row is newer: then the note is about an amendment.
- **Files by hand**: `data/missing/bylaws/<document id>.docx` holds files that the archive lacks and that were
  downloaded from the ministry's site, which cannot be reached from abroad.
- **Site** (regulations too): too many pages for Docusaurus to compile. It builds one per collection, and
  `site/scripts/text-pages.js` makes a copy for each text. In `npm start` only the lists work; use
  `npm run build` and `npm run serve` for the pages.

## Extension orders

`pipeline/israel/extension_orders.py` works from the Ministry of Labor's list of extension orders (צווי הרחבה)
on gov.il. `--fetch` downloads the list and the PDF files to `data/raw/israel/extension-orders/`, `--dry-run`
writes nothing. It needs `pip install pdfplumber` and poppler (`pdfinfo`, `pdffonts`, `pdfimages`, `pdftotext`).

- Files made from text go to `extension-orders/israel/<name>.md`, where the name is that of gov.il. `pdf_text.py`
  works out the order of reading from the place of each character: columns, tables, footnotes, raised numbers.
- `without-text.json` holds all the others with the reason, and `missing.py` makes their pages: files that
  could not be read with certainty, and scans that are mostly wage tables. In a cutting from the gazette other notices
  stand around the order: `find_order` takes it from its title to the minister's signature, and `_PLACES` holds the
  places that were found by hand.
- `data/missing/extension-orders/<name>.md` holds short orders that Vision could not read, or whose tables matter,
  typed from the image of the page. They stand before Vision's text.
- Every word and number of a page must also be found by `pdftotext`, which reads the files in its own way. If one
  is not, there is no page. `SEEN` lists the few places where `pdftotext` is the one that errs, each compared
  with the image of the page.
- Some files name a character wrongly, such as a dot that is stored as a space. `_GLYPHS` in `pdf_text.py` holds
  the right names, taken from other files with the same font.
- The list does not say which orders are in force. "בוטל" is shown only where the ministry wrote מבוטל.

## Scans read by Google Vision

`pipeline/israel/scan.py treaties` (or `extension-orders`) sends every scanned file to Google Vision and keeps what
it read, word by word with the place of each word, in `data/ocr/israel/<collection>/<name>.json.gz`. That costs money
($1.50 per 1,000 pages; the scan of December 2026 was 20,400 pages), so the folder is kept on the branch `ocr` of this
repository and not on `main`. Get it back with `git fetch origin ocr && git archive origin/ocr data | tar x`. A file that
was read is never sent again, and `--max-pages` stops the script over all its runs (`pages-read.txt`).

`scanned.py` makes the text. The letters come from Vision; the order is worked out from the places of the words: the
strip of the facing page is cut off, the columns are read from right to left, the other language, page numbers and
running heads are left out, and words cut at the end of a line are joined. Words are not corrected. The exceptions are
the words "סעיף" and "סימן" before a number in a heading, and gershayim that were read as "יי". `[?]%` marks a number that was not read.

A text is shown only when nothing speaks against it (`against`): the share of doubtful and unknown words, words that
do not join, columns read as one, words of the other language, tables, article numbers that jump, or a strip that may
be a column. The limits were set by comparing pages with the scans by eye. Where something speaks against a file, the pages that it
comes from are left out one by one (`body_of`), and a note with a link to that page of the official file stands in their
place; what is left has to pass the same test, and at least 60% of the pages must remain. A table of an order is left out
the same way. In a treaty of several files, a file that cannot be read gets a note, unless it is the first one. An
article number that was misread is settled only where the numbers before and after it leave no doubt. The pages carry `recognised: true`, and the
site says on them "זוהה אוטומטית" with a link to the file. `pipeline/tests/test_scanned.py` holds the cases that went wrong.
It needs numpy.

## Treaties

`pipeline/israel/treaties.py` works from the Ministry of Justice's collection of treaties (כתבי אמנה) on gov.il.
`--fetch` downloads about 2.5 GB to `data/raw/israel/treaties/` and keeps only the files made from text; scans are
noted in `info.jsonl` and deleted. It needs pdfplumber, poppler and LibreOffice (`soffice`), for the `.doc` files.

- The files hold two columns, Hebrew and English. The page has the Hebrew one; the file has the others.
- `treaties/israel/without-text.json` holds the treaties without a text, with the reason (`missing.py` makes their pages): files, scanned or not, that could not
  be read with certainty. Each run prints the reasons. In December 2026: 173 of 1,280 treaties, and 19 of 145 extension orders.
- PDF: every word of the Hebrew column must also be found by `pdftotext`, and the other way round. Word: the same
  against LibreOffice's plain text, which also supplies the automatic numbers.
- Subject, party and dates come from the collection's index (a PDF of 2017). A few numbers in the list belong to
  another treaty, so a row is used only if its name agrees; a date that is not clear is left out.
- `_SAME` joins the names that the index writes in several ways.

## QA of all pages (2026-12-30)

- `data/missing/municipal-names.json`, `filed`: bylaws that the ministry lists under another town than their own.
- After `municipal.py` always run `municipal_gazette.py` and then `missing.py`: they put back what it takes out.
- `scanned.py` drops running feet and printers' lines wherever they stand; where that would hide a page, the feet stay (`body_of`).
- Known and left: small slips of recognition in scanned pages (they are labelled), and typing slips that the official files themselves have.
