# Israel pipeline: consolidated laws

Replaces the PDF + OCR + Gemini pipeline (`PIPELINE.md`), which converts the original enacting
bill and therefore misses every later amendment.

```
Hebrew Wikisource "מקור:" pages   Knesset OData register
        │ israel/wikisource.py            │ israel/knesset.py
        ▼                                 ▼
   israel/openlaw_parser.py ──► pending amendments
        ▼
   israel/validate.py   (an error blocks the law; its old page stays)
        ▼
   data/laws/israel/<id>.json    canonical structured text (common/law_model.py)
        ▼
   laws/israel/<id>.md           rendered by common/law_markdown.py
```

```bash
python pipeline/israel/convert.py --law-id 2000037          # one law (repeatable)
python pipeline/israel/convert.py --all --dry-run           # test every law, write nothing
python pipeline/israel/convert.py --law-id 2000037 --offline  # re-render from cached downloads
python pipeline/israel/tests/test_openlaw.py
```

Standard library only: no API key, no LLM. The same downloads always give the same files.

## Source

[ספר החוקים הפתוח](https://he.wikisource.org/wiki/ויקיטקסט:ספר_החוקים_הפתוח), a project of Wikimedia
Israel and the Public Knowledge Workshop (הסדנא לידע ציבורי). Licence **CC BY-SA 4.0**: each page credits
the source and revision and is distributed under the same licence. It is not an official text; the
binding text is the one published in Reshumot.

Pages are matched by the Knesset law id inside the source page, never by title.

## What is checked

- **Nothing lost or added.** The words of the source are extracted a second time by separate code and
  must equal the words in the JSON, and all of them must appear in the Markdown.
- **Unknown markup is refused**, not skipped.
- **Freshness.** Amendments in the Knesset register that are newer than everything the text cites are
  listed on the page. Bills are matched by year and gazette page, so this can miss a gap; older
  mismatches are not reported because omnibus bills are cited by a different page in each system.
- **Links** are made only when the target is known. Otherwise the text stays plain.

What is *not* checked: whether the source's editors consolidated an amendment correctly.

## Status

111 laws are converted. A dry run over all 121 published laws on 2026-12-22 passed 111. The other 10
use tables with merged cells (2000017, 2000193, 2000302, 2000355, 2000595, 2000607), column templates
(2000349, 2000475, 2001111) or an image (2000468).

## Adding a country

Write a fetcher and a parser that return a `Law` (`common/law_model.py`). The JSON format and the
Markdown renderer are shared; the caller passes labels in its own language. The UK pipeline still has
its own model (`uk/ir.py`) and has not been moved yet.
