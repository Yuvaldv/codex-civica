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

## Next

1. `python3 pipeline/israel/history_fetch.py < data/history/2000613-revisions.txt` (one version for each day the page changed;
   goes on from where it stopped).
2. Let the parser accept headings such as `==== ((([[סעיף 76א]])))` in the versions of 2014-2016.
3. Follow each section through the versions; give each change its kind, amendment and days.
4. Write the 22 sections in between from the amendments, and check that they lead to the wording of 2014.
5. The view: day picker, sign on every old wording, what changed since.
