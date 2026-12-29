# Google Vision: old treaties, and laws and regulations that exist only as scans

Run in the cloud environment: the key for Google Vision exists only there (`pipeline/common/vision.py`).

**Why.** On branch `germany` everything with digital text is done: treaties of 1999-2022 (`treaties/germany`), and laws and
regulations that a digital gazette could fill. What is left exists only as scans with a poor text layer:

- about 4,950 treaties of 1951-1998 in Bundesgesetzblatt Teil II (roughly 50,000 pages);
- laws and regulations of which `gesetze-im-internet.de` has only the heading ("Only the heading" in `data/germany/gaps.md`);
- a few scanned issues since 1999 ("a scan" in `data/germany/gaps-more.md`).

**Rules.** Text stays verbatim German: no corrections, no guesses, list what is uncertain. Never print or look for the key,
never put it in the chat or the repo. Start from `origin/germany`, work on a branch `germany-vision` and push only that.
Never push or merge to `main` (every push there publishes the site) or `germany`. No pull request.
The user is not technical: report in short, plain English, and call things laws, regulations or treaties, not "texts".

## Part 1: a test of at most 60 pages

1. Read `pipeline/GERMANY_PIPELINE.md`, then see how `pipeline/israel/treaties.py` and `scanned.py` use Vision. Check access with
   one page. If Vision or media.offenegesetze.de cannot be reached, stop and say which host is blocked. Do not work around it.
2. At most 60 paid pages in all: use `Budget` with 60, and keep every answer so that no page is paid for twice.
3. From `https://media.offenegesetze.de/<bgbl1|bgbl2>/<year>/<file>`, first PDF page and number of pages:
   - laws, regulations and notices (their ids): `bgbl1_1950_27.pdf` 8 (1) `eheanerkg`; `bgbl1_1950_49.pdf` 4 (1) `bosaano`;
     `bgbl1_1965_53.pdf` 14 (1) `stvghbetr_ndv`; `bgbl1_1967_47.pdf` 4 (1) `wzg_35afgbek`; `bgbl1_1986_27.pdf` 16 (1)
     `wzg_4edlmetbek`; `bgbl1_1995_31.pdf` 24 (1) `bkorgerl1995-05bek`; `bgbl1_1994_87.pdf` 59 (5) `bkorgerl1994bek`;
     `bgbl1_2010_18.pdf` 70 (1) `wbgart13inkrbek`
   - treaties: `bgbl2_1955_10.pdf` 3 (2), `bgbl2_1973_20.pdf` 3 (2), `bgbl2_1988_2.pdf` 2 (6, two languages in columns),
     `bgbl2_1996_20.pdf` 2 (4)

   A page can hold the end of one text and the start of the next.
4. Compare Vision with the text layer of the PDF and, by eye, with the picture of the page: errors per page, umlauts and ß,
   §, numbers and dates, hyphenated words, order of columns, and whether the columns of two languages can be told apart.
5. Commit under `data/germany/vision-test/`: the kept answers, the plain text of each page and a short `report.md` with
   examples of errors, pages used, and the price for all the treaties (look up the current price; do not trust memory).

**Stop here.** Say whether Vision works, how accurate it is on old and newer scans, and what everything would cost. Go on only
when the user has said yes to that price.

## Part 2: after the user's yes

1. The missing laws, regulations and notices first: the list above, then `bgbl1_1965_43.pdf` 1 (24) `wobau_ndg_1965`,
   `bgbl2_1986_38.pdf` 31 (34) `intwarenbez_bkv`, `bgbl2_1988_2.pdf` 2 (40) `sozsichabk1985rvbgdvbgcang`, and whatever else
   of "Only the heading" can be found in the Bundesgesetzblatt. Fill the pages the way `gazette_texts.py` does (`wording_from` …).
2. Then the treaties, newest first. `fetch_treaties.py --index` makes the list; `treaties.py` has the rules for what is a treaty
   (`kind_of`), where it starts and ends (`find`), and the front matter. Vision gives words with positions: turn them into the
   `Line`s that `gazette_pdf.Reader` works with, so that columns, languages, headings and items are treated as for digital PDFs.
3. Set a budget for each run that the user has agreed to, keep every answer, and be able to go on after a stop.
4. Every page made from a scan says so (`recognised: true`; the site already has this for Israel), with the uncertain places listed.
5. Commit and push in portions to `germany-vision`, and finish with what is done, what is missing and what is uncertain.
