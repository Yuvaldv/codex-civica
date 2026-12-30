# Germany: where the work stands (30 December 2026, 17:00 UTC)

**Do not publish the German treaties yet.** Two conversions are running, and the site was not built since they began.

## Done
- All approved scans are read: 46,695 pages of the limit of 65,000. The answers are on the branch `ocr-germany`.
- Treaties since 2023: 519 of 524. Treaties from scans: 1998 back to 1966. Digital issues made again: 1999 to 2016.
- Everything that is missing has a page with the reason, the original and who can help (`missing.py`).

## Known faults in the pages on this branch
- **Treaties from scans: up to about 1,000 letters may be missing on the last page of an issue**, where text stands below the
  notice of the publisher ("Herausgeber: …"); the address of the publisher stands in the text of 74 pages. The reader is fixed
  since 30 December, 19:00 UTC; the 493 pages concerned are being made again.
- `bgbl2-2022-24-20` (anti-doping list): three lines at the end of the alphabetical index run across the columns.
- `bgbl2-1997-38-7`: 845 uncertain places, because its PDF has no text layer to compare with.
- About 200 treaties that are printed in several languages still have some lines in English or French; nothing German is lost by that.
- Treaties 2017–2022 are of an earlier converter until `treaties.py --year` was run for them again.

## Next steps
1. `scan_treaties.py` once more for the last treaty of every issue 1951–1998 (free), and `treaties.py --year Y` for 2017 to 2022.
2. The failures of both once more: the reader became better while they ran (index with wrong pages, imprint, lists of names).
   `treaties.py` calls three entries of 2001 "a scan": read them with `scan_treaties.py`.
3. `missing.py`, `gaps_more.py`, tests, site build (stop everything else first: it needs about 12 GB), `check_site.py`, look at pages, push.
4. Other official sources for the texts with only a heading, and for issues of which the source has only a part.
5. State laws of all 16 states, then municipal laws: only after the federal law is finished, and only after the owner approves.
