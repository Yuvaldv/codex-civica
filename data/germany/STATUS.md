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
    which wants automatic readers to identify themselves with a contact. Not done without the owner's yes.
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
2. State laws of all 16 states: report on the sources and their terms and a sample first. Then municipal laws.
