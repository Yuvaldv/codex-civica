# Codex Civica

The laws of the world as clean, readable, searchable text. Free, with no sign-up.

> **Live:** https://yuvaldv.github.io/codex-civica/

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
| Israel | Published | About 1,070 laws, 4,900 regulations and orders, 6,100 municipal bylaws, extension orders and treaties |
| United Kingdom | Draft: not in the menu, not indexed by search engines | A first batch of Acts |
| More countries | Planned | |

Each country is prepared as a draft while the site stays live, and is published once it is ready: see [`pipeline/ADDING_A_COUNTRY.md`](pipeline/ADDING_A_COUNTRY.md).

## How it works

```
source of the country  →  strict parser  →  one model of a law  →  markdown  →  site
```

The parsers are ordinary code with fixed rules: the same source always gives the same page, and a file they do not understand is reported and not guessed. The model and the markdown are shared by the countries that have moved to them; what differs is where the texts come from and how they are read.

| Country | Sources and steps |
|---|---|
| Israel | [`pipeline/ISRAEL_PIPELINE.md`](pipeline/ISRAEL_PIPELINE.md) |
| United Kingdom | [`pipeline/UK_PIPELINE.md`](pipeline/UK_PIPELINE.md) |

[`pipeline/PIPELINE.md`](pipeline/PIPELINE.md) describes an earlier way of working, which read scanned files with OCR and a language model. The published laws no longer come from it.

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

The laws of Israel are adapted from the [Open Law Book](https://he.wikisource.org/wiki/ויקיטקסט:ספר_החוקים_הפתוח) on Hebrew Wikisource, under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). UK Acts come from legislation.gov.uk under the [Open Government Licence v3.0](https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/).
