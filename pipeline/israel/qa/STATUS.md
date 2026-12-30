# QA of the Israel pages: where it stands (2026-12-30)

On branch `original-laws`, not on `main`, so not published.

Done here: titles of bylaw sections joined with their numbers; reversed brackets in bylaws; bylaws listed under a wrong town;
entities, blank form lines, stray wiki marks and several first-level headings in laws and regulations.

Open:
- Scanned treaties: `scanned.py` now drops running feet and printers' lines, but the pages in `treaties/` were NOT replaced.
  Rebuild (`treaties_rebuild.py`, about 40 minutes; its paths are those of the old scratch folder), check that no treaty text
  is lost, and look at the ones printed as LOST. Extension orders use the same reader and were not rebuilt either.
- Bylaws: `same_bylaw` was tightened after the last run (15256, listed for Dimona, holds Tel Mond's). Run municipal.py,
  municipal_gazette.py, then missing.py. A run deletes 13000 and 13217: find out why, they were kept from git.
- convert.py reported 11 laws with "no source page found": check that it is only the offline cache.
- Not run since these changes: the site build and the full tests; add tests for `number_titles` and the brackets.
- Still to fix: 7 laws and about 280 regulations that say "הטופס הושמט"; glued words in scans; lost letters of a symbols font
  (free-import-order-2014, bylaws 14012, 14108, 13561, 7688); gaps in section numbers; three weak scanned orders.
- Then: a sample against the official files, and a look at each kind of page on a desktop.
