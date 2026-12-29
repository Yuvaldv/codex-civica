# Germany

Federal law from [Gesetze im Internet](https://www.gesetze-im-internet.de/), the site of the Federal Ministry of Justice and
the Federal Office of Justice: one XML file for each text (`gii-norm.dtd` 1.01). State and municipal law are not included.
Published, but search engines are told not to list it (`"ready": true, "noindex": true` in `site/src/countries/germany.json`).

## Running it

```
python pipeline/germany/convert.py --fetch            # download what changed (about 325 MB the first time)
python pipeline/germany/convert.py --all --dry-run    # test every text, write nothing (half a minute)
python pipeline/germany/convert.py --all              # write every page, and what is missing to data/germany/gaps.md
python pipeline/germany/convert.py --sample           # the texts of sample.txt
python pipeline/germany/tests/test_germany.py
```

Python's standard library is enough. Downloads go to `data/raw/germany`, which is not in the repository.

## Files

| File | Does |
| --- | --- |
| `fetch.py` | downloads; a text that left the official list is named, not deleted |
| `gii_parser.py` | XML → `Law` (`common/law_model.py`); markup it does not know stops that text |
| `kinds.py` | the collection and the kind of a text, from the word its own title uses |
| `validity.py` | the last day, only when the source states one for the whole text without a condition |
| `references.py` | links, only when the target is certain |
| `check.py` | reads the XML a second time and compares every word with the page |
| `convert.py` | runs all of it and writes pages and pictures |

Collections: `laws/germany` (Gesetze), `regulations/germany` (Rechtsverordnungen), `notices/germany` (all other texts:
Bekanntmachungen, Anordnungen, Erlasse, Verträge …). Pictures and PDF files: `site/static/img/germany/<id>/`.

## Rules

- The words are those of the source. A text whose page differs from it in one word or in their order is not written, and is listed.
- What is not a word of the law and comes from the site: the heading "Hinweise der Quelle", and "Abbildung" as the name of a picture.
- The notes of the source on the state of a text are kept word for word: `amended` (Stand, Neufassung), `not_included` (changes not
  in the text yet), `remarks`, `ending` (Aufhebung, Außerkrafttreten).
- `builddate` in the XML is the day the file was made, not the state of the text. It is not shown.
- Footnotes stand after their provision. Where the source prints them inside a table, their numbers stand there as links.
- A provision's own metadata name the part it belongs to ("Art 224"). That is not a heading, and the official site does not show it.
- Where the source has only the heading of a text, the page says so (`missing_text`).
- "nicht darstellbar" is a note of the source for characters or pictures it could not show; the page says so at the top.
- A jump in the numbers of paragraphs, such as (3) → (5), is reported by `convert.py`. In the texts looked at, the source has it too.

## Links

To another text only by its full name, which must belong to one text of the source, and to a provision that exists there.
Within a text only when the sentence names no other text. A link takes in what goes on from it with the same kind of unit
("§ 266 Absatz 1 Satz 3 oder Satz 4"); it leads to the whole provision. Left plain: "§§ 119, 120", annexes, tables, older versions
("in der am 1. Januar 2016 geltenden Fassung"), and targets in `notices`, whose addresses `text-pages.js` does not rewrite.

The site reads the links in a regulation's opening words ("Eingangsformel") to name those laws at its top, to list the
regulation on the pages of those laws, and for the filter by law (`site/scripts/countries/germany.js`). It says only that the
law is named there, not that it is the legal basis. Where a law could not be linked for certain, nothing is shown.
