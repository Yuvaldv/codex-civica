# Codex Civica

The laws of the world as clean, readable, searchable text. Free, with no sign-up.

> **Live:** https://codexcivica.org

## What this is

The law belongs to everyone, yet in many countries it is scattered over government servers, scanned files and hard-to-search databases. Codex Civica turns it into structured markdown and publishes it on one simple site.

It is built for many countries. Israel is the first; the aim is, one country at a time, to cover the whole world.

- **In the original language.** Texts are shown verbatim, not translated or paraphrased.
- **From sources that are named.** Every page says where its text comes from, and links to it.
- **Honest about what is not known.** A text that is not current, was not checked, or differs from an official file says so on the page.

It is an independent project by [JustSocial](https://justsocial.io), not an official publication, and not legal advice.

## Countries

| Country | Status | What is there |
|---|---|---|
| Israel | Published | 1,085 laws, 4,946 regulations and orders, 6,397 municipal bylaws, 126 extension orders and 1,107 treaties (December 2026) |
| United Kingdom | Draft: not in the menu, not indexed by search engines | A first batch of Acts |
| More countries | Planned | |

Each country is prepared as a draft while the site stays live, and is published once it is ready: see [`pipeline/ADDING_A_COUNTRY.md`](pipeline/ADDING_A_COUNTRY.md).

### Israel: where the texts come from

The Open Law Book is a volunteer project and not an official text, so its laws and regulations are checked against the official publications.

| Collection | Text | Checked against, or completed from |
|---|---|---|
| Laws | The Knesset's register says which laws are in force. The consolidated text is mostly that of the [Open Law Book](https://he.wikisource.org/wiki/ויקיטקסט:ספר_החוקים_הפתוח); 11 laws come straight from the official files | Every word is compared with the Knesset's official files of the law and its amendments. Slips confirmed there are mended, and missing amendments since about 2003 were added |
| Regulations and orders | The Open Law Book; four orders from the ministries' own files | The official booklets of the gazette (Reshumot), word for word. Results are on each page |
| Municipal bylaws | The Interior Ministry's database, mostly through the copy kept by [over.org.il](https://www.over.org.il) | Bylaws that it lacks come from the gazette's booklets, and four from the council of Elkana |
| Extension orders | The Ministry of Labor's files on gov.il | Scans are read by OCR and labelled |
| Treaties | The Ministry of Justice's collection on gov.il | Scans are read by OCR and labelled |

What is still missing (December 2026): the text of one Ottoman law and of four bylaws, whose pages say why and what a reader can do; 173 treaties
and 19 extension orders that could not be read reliably and have a page with the reason and a link to the official file; and single pages
of other scans, replaced by a link to that page. Whether regulations, bylaws, orders and treaties are in force today was not checked, and their
pages say so.

## How it works

```
source of the country  →  strict parser  →  one model of a law  →  markdown  →  site
```

The parsers are ordinary code with fixed rules: the same source always gives the same page, and a file they do not understand is reported and not guessed. Scanned files are read by OCR (Google Vision); the pages say so, and what was not read with certainty is left out and linked. The model and the markdown are shared by the countries that have moved to them; what differs is where the texts come from and how they are read.

| Country | Sources and steps |
|---|---|
| Israel | [`pipeline/ISRAEL_PIPELINE.md`](pipeline/ISRAEL_PIPELINE.md) |
| United Kingdom | [`pipeline/UK_PIPELINE.md`](pipeline/UK_PIPELINE.md) |

[`pipeline/PIPELINE.md`](pipeline/PIPELINE.md) describes an earlier way of working, which reconciled OCR with a language model. The published laws no longer come from it.

## Repository structure

```
laws/<country>/               one markdown file for each law
regulations/<country>/        regulations, orders and rules
municipal/<country>/          municipal bylaws
extension-orders/<country>/   extension orders of labour agreements
treaties/<country>/           treaties
data/                         the structured form of the laws, and results of checks
pipeline/common/              the model of a law and the markdown writer
pipeline/<country>/           fetching and parsing for one country, with its tests
site/                         the Docusaurus site; search is a static index made at the end of the build
```

## Running the site

```bash
cd site
npm install
npm run build && npm run serve
```

## Design principles

- **Never invent text.** Prefer omission over invention.
- **Preserve legal language and numbering exactly**, as in the source.
- **Never correct silently.** Where two sources differ, show it and let a person decide.
- **Mark uncertainty.** A visible warning is better than silent confidence.

## Contributing

Corrections, and help with a new country, are welcome: open an issue or a pull request, or write to [contact@justsocial.io](mailto:contact@justsocial.io).

Most consolidated laws and regulations of Israel are adapted from the [Open Law Book](https://he.wikisource.org/wiki/ויקיטקסט:ספר_החוקים_הפתוח) on Hebrew Wikisource, under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). The other Israeli texts come from official files, named on each page. UK Acts come from legislation.gov.uk under the [Open Government Licence v3.0](https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/).
