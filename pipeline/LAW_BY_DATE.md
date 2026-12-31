# A law as it stood on a day (in work, branch `law-by-date`)

Decided by the owner: a view that goes along through the whole site. The reader picks a day, and laws show the wording of
that day, 20 years back. The view is not for search engines: they see only the wording of today. First law: 2000613,
planning and building. Nothing of this goes to `main` before the owner says so.

Rules: nothing is guessed; a section whose history does not work out is said to be unverified; publication and start of
effect are two dates; temporary provisions are marked; an old wording always carries a clear sign.

## What was found

- Wikisource keeps old versions of the source page: July 2006 (revision 19025, current to booklet 2057 of 2006), then from
  October 2014 (571030) to today. Between them lies a gap that the official files have to fill.
- 2006 against 2014: 459 sections are in both, 261 of them word for word the same; most of the others differ in spelling.
- Of the 2014 units, 459 have no amendment from the gap, 147 have one (so 2006 = before, 2014 = after) and 22 have two or
  more. Only those 22 need a wording in between, from the files of the amendments: 1, 6א, 18, 19, 33א, 47, 48ג, 48ד, 83ג,
  88, 118, 145, 147, 149, 151, 158ז, 198, 265 and four in the schedules.
- The 2014 page has marks of its own for the start of effect, such as "מיום 1.1.2016, יוחלף לנוסח זה".
- The Knesset register (`register` in data/raw/israel/openlaw/2000613.json) has the day of publication of each amendment.
- A change without a new citation in the heading of the section is a correction of typing (it holds for all earlier days
  too), a start of effect, or the end of a temporary provision.

## How it is made

1. `history_fetch.py`: old versions of the source page, one for each day it changed.
2. `history_early.py`: 2006-2014. Sections with one amendment go from the 2006 wording to that of 2014; those with more are
   written step by step in `data/history/<law>-early.json`, and the last step must be the wording of 2014.
3. `history_dates.py`: 2014 to today. Follows each section and gives each change its day; what the rules cannot know is in
   `data/history/<law>.json` (`changes`; `late`: words that the source added years after; `day_names`).
4. `python3 pipeline/israel/history_build.py <law>` writes `site/static/history/israel/<law>.json`. It stops if the wording
   of today is not word for word as in the page, or if a day has no amendment or event.
5. In the site: `src/lawDate.js` (the day), `LawDatePicker.jsx` (top bar), `LawAtDate.jsx` (bar under it), `oldWording.js`
   (puts the sections in the page). A history made from another version of the text is left out of the build, with a warning:
   after an update of a law, fetch its new versions and build its history again.

Known: the day of amendment ח-6 (Kinneret shores) at the start of 2009 is not certain, and the page says so. Notes such as
"from 1.1.2016 replaced by" stand in old wordings as the source had them.
