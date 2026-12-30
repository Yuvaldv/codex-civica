# Germany: where the work stands (30 December 2026, paused)

**Do not publish the German treaties yet.**

## Known faults in the pages on this branch
- `laws/germany/wobau_ndg_1965.md`: in some places two columns were read across. The reader is fixed; the page is not made again yet.
- Treaties 1999–2022: an earlier converter dropped words in some of them (18 of the first 447 compared). The converter is fixed; the pages are not made again yet.
- The 72 treaties from scans were made before the reader learned ruled tables, empty pages in the source and missing articles.

## Next steps
1. `scan_texts.py` (free), then look at `wobau_ndg_1965` and `intwarenbez_bkv`: both change a lot, the second was not looked at.
2. `treaties.py --year 1999` … `--year 2022`: look at the differences in git; pages that fail are deleted.
3. `scan_treaties.py --year Y --read` (paid, newest first), then without `--read` (free). Read so far: 1998 to 1992, and part of 1991.
   First copy `data/ocr/germany` from the branch `ocr-germany`, so that nothing is paid twice. `pages-used.txt` there counts the
   pages; the limit is 65,000. Only one process may read at a time. Afterwards commit the folder to `ocr-germany`.
   The last change of the reader (`_gutter`: where the white between two columns is) was tried on the 12 laws only.
4. Issues since 2023: 354 PDF files were downloaded, but they are not in the repository. `fetch_bgbl.py`, then `recent_treaties.py`.
5. `gaps_more.py`, tests, site build, `check_site.py`, look at pages, push.
6. Other official sources: for the 119 texts with only a heading, and for issues of the 1960s of which the source has only page 1.
7. State laws and municipal laws: first a report on sources and terms of use, and a sample.
