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

## All other laws

The planning law was settled by hand (steps 1-4 above). For the others the same is done by rules only:

1. `history_fetch.py <law ...>`: all versions of the source page since 2006, in `data/raw/israel/history/`.
2. `history_effect.py`: reads in each booklet the clauses "this law starts on ..." and writes `effect.json`: for each law a
   day, days of single sections, and the clauses it could not settle (`unclear`; `maybe`: a day is named, but a minister may
   put it off). `history_published.py` reads the day of publication from the booklet where the register doesn't settle it
   (`data/history/published.json`); then run `history_effect.py` again. What a person read in a booklet is in
   `data/history/effect-hand.json` and goes before the rules.
3. `history_follow.py`: follows each section through all versions and joins each change to its amendment.
4. `history_undo.py`: where the source has only the wording after an amendment, takes the change back by the words of the
   booklet ("instead of A will come B"). It gives up when a word is found in more than one place.
5. `python3 pipeline/israel/history_pages.py [law ...]` writes the files; `history_pages.py unchanged` writes an empty one
   for laws not amended since 2006. It refuses 2000613. All laws: some 20 minutes, 5 GB of memory; not beside a site build.
   For each law it leaves `data/raw/israel/history/doubts/<law>.json`: the clauses that leave a day uncertain.

What the reader is told: the wording is unknown (the nearest later one stands there with a sign); the day was not checked;
the day can be put off and nobody checked if it was; the wording was worked out from the booklet and not read in the source.

Traps met on the way: the start clause of a whole new law that stands inside a booklet is not about the other laws there;
numbers printed with a space ("49 כב") are one number; one entry of the list can hold several amendments.

### Amendments that no section tells of

An amendment can stand in the law's list and leave no trace: the source updated a sum without a mark, or entered the words in
a way that can't be tied to a day. `loose()` in history_pages.py finds them, and the page says that they exist, with links to
them. A law that has any never says "the wording was the same as today". Sections whose wording isn't known until today show
today's wording under a line that says so.

### Traps

- One file on the Knesset's site can hold the end of one law, a whole second law and the start of a third. A clause on the
  start of effect counts only for the laws amended by its own act.
- A clause can begin with "subject to…" or have a second half with another day. A clause that a list follows is "unclear".
- `data/history/effect-hand.json` holds days read by a person; they go before the rules.
- In the planning law, the 2008 law on the Gush Katif evacuees is in the list but isn't counted in the sections' citations:
  see "citations" in data/history/2000613.json.
- An amendment made in the same year as the law itself is counted by the sections from 1: the law isn't counted ("תשפ\"ו" is the first
  amendment). The list of amendments does begin with the law.

## Regulations

The same programs, with the word `regulations` first:

```
python pipeline/israel/history_fetch.py regulations          # all versions of the source pages (hours)
python pipeline/israel/history_booklets.py                   # the booklets of the Ministry of Justice (hours)
python pipeline/israel/history_gazette.py                    # days of publication and of effect
python pipeline/israel/history_pages.py regulations          # those that were amended since 2006
python pipeline/israel/history_pages.py regulations unchanged
```

The first two carry on from where they stopped. The files stand beside those of the laws, in `site/static/history/israel`: the ids differ.

What isn't as with the laws:

- **The day of publication** is the Hebrew date on the first page of the booklet, turned into the common one.
- **A booklet holds several acts.** `act_for()` finds the one that amends the regulation: by its title, by its opening words, or as the only
  one that names it. If none can be told, the day of publication is used with the note that the day wasn't checked.
- **The terms.** `as_law()` rewrites the act outside quotation marks ("תקנה 5 לתקנות העיקריות" → "סעיף 5 לחוק העיקרי"), so that the readers
  made for laws can read it. Quoted text is never touched.
- **Notices of new sums** ("הודעה") have no clause about the start. Their day stands in the opening words ("מיום ... (1 בינואר 2010)"), and
  often is before the publication. A heading that says "(תיקון: [הודעות])" is changed by every notice.
- **A booklet may amend the same regulation twice**, each time with another day of start. They are told apart by what the source calls them,
  else by their order; a notice of new sums is looked for among the notices. When they can't be told apart, only a day they share counts.
- **The act's own start clause** is read even when a quotation before it was never closed in the file.
- **A regulation that the source renamed** is found by the subject in its brackets, or by `RENAMED` in `history_gazette.py`.
- **The day a regulation was made** isn't in the register for hundreds of the new ones; it is read from their own booklet.
- A regulation whose page begins without a heading gets no history.

Numbers (1 January 2027): 4,879 regulations have a history; 3,209 of them weren't amended since 2006, 1,670 were, with 17,629 sections that
changed 25,952 times. 8,629 wordings are said to be unknown (nearly always the oldest one, before the first amendment the source recorded),
and 4,332 changes carry the note that their exact day wasn't verified. 45 amended regulations have no history: 22 whose day of making isn't
known, 16 whose page begins without a heading, and 7 others.
