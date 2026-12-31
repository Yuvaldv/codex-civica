# Germany: where the work stands (31 December 2026)

**Nothing is published.** The branch waits for the owner's yes before it goes to `main`.

## Done
- All approved scans are read: 59,595 pages of the limit of 65,000 (about $89). The answers are on the branch `ocr-germany`.
- The issues of which the usual source has only the supplement come from the archive of the publisher (`archive.py`).
- Everything that is missing has a page with the reason, the original and who can help (`missing.py`).
- The numbers of what is there and what is missing: `gaps-more.md` and `gaps.md`.

## What is missing, and why
- About 40 treaties whose file in the archive leaves out the last page, because the next notice begins on it (`CUT` in `archive.py`).
  They are not shown in part. Another official source would have to have the page.
- About 11 treaties of which a page is missing in the only official file.
- The other treaties did not pass a check: mostly columns or tables that cannot be put in order with certainty.
- Laws, regulations and notices with only a heading: the official source has only the heading, and the gazette was no help.

## Known faults in the pages on this branch
- `bgbl2-2022-24-20` (anti-doping list): three lines at the end of the alphabetical index run across the columns.
- `bgbl2-1997-38-7`: 845 uncertain places, because its PDF has no text layer to compare with.
- About 200 treaties that are printed in several languages still have some lines in English or French; nothing German is lost by that.
- `regulations/germany/elektrostoffv.md` has the head of a page in its text. It stands so in the source of the government.

- Seven treaties have the head of a page once or twice in the text, misread in a way no rule catches: `bgbl2-1952-4-1`, `-1960-13-1`,
  `-1987-3-11`, `-1990-3-4`, `-1990-44-2`, `-1991-34-14`, `-1996-41-15`.

## Last checks (31 December 2026)
Tests, full build and `check_site.py` passed: 532,159 links, none broken, every German page noindex. 245 pages were opened at 1280 and 375 pixels.

## Next steps
1. The owner decides about publishing.
2. State laws of all 16 states: report on the sources and their terms and a sample first. Then municipal laws.
