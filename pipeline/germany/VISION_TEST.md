# Test: Google Vision on scanned gazette pages

Run in the cloud environment: the key for Google Vision exists only there (`pipeline/common/vision.py`).
A test only. Do not change any published text.

**Why.** 167 German texts have only a heading at gesetze-im-internet.de. Many were printed in the Bundesgesetzblatt, whose
issues of 1949-2022 are free PDFs at media.offenegesetze.de; old issues are scans with a poor text layer. International
treaties (Bundesgesetzblatt Teil II, about 30,000 items) would come from the same place.

**Rules.** Text stays verbatim German: no corrections, no guesses, list what is uncertain. Never print or look for the key,
never put it in the chat or the repo. Start from `origin/germany`, work on a branch `germany-vision-test` and push only that.
Never push or merge to `main` (every push there publishes the site) or `germany`. No pull request.
The user is not technical: report in short, plain English.

1. See how `pipeline/israel/treaties.py` and `scanned.py` use Vision. Check access with one page. If Vision or
   media.offenegesetze.de cannot be reached, stop and say which host is blocked. Do not work around it.
2. At most 60 paid pages in all: use `Budget` with 60, and keep every answer so that no page is paid for twice.
3. From `https://media.offenegesetze.de/<bgbl1|bgbl2>/<year>/<file>`, first PDF page and number of pages:
   - `bgbl1_1950_27.pdf` 8 (1), `bgbl1_1950_49.pdf` 4 (1), `bgbl1_1965_53.pdf` 14 (1), `bgbl1_1967_47.pdf` 4 (1),
     `bgbl1_1986_27.pdf` 16 (1), `bgbl1_1995_31.pdf` 24 (1), `bgbl1_1994_87.pdf` 59 (5), `bgbl1_1998_73.pdf` 4 (2)
   - treaties: `bgbl2_1955_10.pdf` 3 (2), `bgbl2_1973_20.pdf` 3 (2), `bgbl2_1988_2.pdf` 2 (6, two languages in columns)

   A page can hold the end of one text and the start of the next.
4. Compare Vision with the text layer of the PDF and, by eye, with the picture of the page: errors per page, umlauts and ß,
   §, numbers and dates, hyphenated words, order of columns, and whether the columns of two languages can be told apart.
5. Commit under `data/germany/vision-test/`: the kept answers, the plain text of each page and a short `report.md` with
   examples of errors, pages used, and the estimated pages and cost for all of Teil II. Do not commit the PDFs.

**Done** when the branch is pushed and the last message says whether Vision works, how accurate it is on old and newer
scans, whether treaty columns can be told apart, the pages used and the estimated cost.
