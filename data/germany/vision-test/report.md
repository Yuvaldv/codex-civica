# Google Vision: test on 26 scanned pages (30 December 2026)

Part 1 of `pipeline/germany/VISION.md`. 26 paid pages of at most 60: 12 of laws, regulations and notices, 14 of treaties, 1950–2010.
`answers/` has the kept answers of Vision, so no page is paid for twice; the `.txt` files are the plain text, uncorrected.

## How it was checked

- Every word on all 26 pages was compared with the text layer of the PDF, and with the words of the finished German pages.
- Five pages were also compared with the picture by eye (1950 twice, 1955, 1965, 1973), and the German half of one of 1996.
- A mistake that both readings share and that gives a real word would only be found on the pages read by eye. None was found there.

## Result

About 40 wrong words in 13,429: 99.7 % are right. Old pages are not worse than new ones: the faint page of 1950, on which the text
layer is unusable, has two wrong signs and one wrong word. Most differences between the two readings are mistakes of the text layer.

| What | Finding | Examples (Vision → page) |
| --- | --- | --- |
| § | 3 of 39 wrong | `$ 3` → § 3 |
| Umlauts, ß | a few | `ERWAGUNG`, `Andert`, `ausūbt`, `maẞgebend`, `EheschlieBung` |
| Letters alike | the most frequent slip | `Emennung` → Ernennung (5 times), `VMBI` → VMBl, `durdi` → durch |
| Numbers and dates | no mistake found in the German wording | one item `i)` read as `1)` in the English |
| Quotation marks | the weakest point | opening marks missing (`„(2)`, `„a)`), different kinds of closing marks |
| Other signs | rarely | a dash missing before “SIND wie folgt”, `:` read as `;` |
| Order | columns right on all pages; single words out of place | “an,” (1950), “bezeichneten Hoheitsgebieten” (1973) |
| Two or three languages | columns are read apart | 1955 (three), 1988 and 1996 (two) |

The certainty that Vision gives is not enough to find mistakes: `Emennung` counts as certain. A page needs the second reading (text
layer) and the word list too. Where they differ and the picture does not decide, the place is listed as uncertain.

## Price

[Google's price list](https://cloud.google.com/vision/pricing?hl=hu): “Document Text Detection” costs $1.50 for 1,000 pages; the first 1,000 a month are free.
Read through a web search on 30 December 2026, in localised versions of the page. Taxes are not included.

- 4,956 treaties of 1951–1998: about 57,800 pages. For 595 of them, the last in their issue, the length is worked out or estimated.
- 131 laws, regulations and notices with only a heading, and 13 scanned entries since 1999: some hundred pages, not counted exactly.
- Together about 59,000 pages: **about $90**. A limit of 65,000 pages would cap it at $97.50.
