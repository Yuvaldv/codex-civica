# Adding a country while the site is live

A country is either a draft or published. The switch is `ready` in the country's file, `site/src/countries/<country>.json`.

| | `ready: false` | `ready: true` |
|---|---|---|
| Pages reachable by address | yes, with a "Draft" notice | yes |
| Navbar, home page, search | no | yes |
| Sitemap | no | yes |
| Search engines | `noindex` | listed |

With `noindex: true` next to `ready: true` a country is published, but stays out of the sitemap and search engines.

Today: Israel is published, Germany is published with `noindex`, England is a draft. Drafts are public to anyone who has the address, so nothing
that must stay private belongs in one.

## What every country gets

- **An interface in its own language**: menu, filters, search, labels, notices, dates, accessibility menu, page titles
  and descriptions. A country with several official languages is decided case by case.
- **Its own collections**: laws, regulations and municipal law, and whatever else its legal system has. Israel, for
  example, also has extension orders and treaties. A collection takes the name it has in that country, and one for
  which no free and reliable source exists is left out, and the index page says so.
- **Text verbatim**, in the original language, without translation or paraphrase.

## What a country is made of

| File | What is in it |
|---|---|
| `site/src/countries/<country>.json` | Language, direction, flag, `ready`, and the collections: names, menu, filters. List it in `countries/index.js` |
| `site/src/words/<language>.json` | The words of the interface, shared by all countries of one language. A country can word some differently under `words` in its own file |
| `site/scripts/countries/<country>.js` | `describe` for each collection: name, year, subject, state and description of a text, from its front matter |
| `site/src/countries/<country>/` | Optional: notices and credits of its own around the text, listed in `countries/pages.jsx`. Without it a page has the labels, the source, the licence and "not an official version" |
| `<collection>/<country>/` | The texts, with `index.md` (the words of the index page, `<CollectionIndex />`) and `page.md` (copy Israel's) |

The menus, filters, search, addresses and sitemap follow from these files. `scripts/check-words.js` runs before every
build and stops it if a language lacks a word or a country lacks a file.

- **Give every collection of a new country `"mould": true`.** Its pages are then written in seconds after the build.
  Without it Docusaurus compiles each text, which is slow for thousands of them; only the laws of Israel and England do.
- Each country has its own lists and its own search index, in its language, so readers do not load other countries.
- Search handles Hebrew prefixes, and drops accents in Latin letters (Bürger, burger). Japanese, which has no spaces
  between words, needs work before its turn.
- Still in English on every page: the bar and the footer, and a few labels of Docusaurus for screen readers.

## Stages

1. **Source.** Official or reliable, machine-readable, and free to republish. Write down the licence, the
   credit it asks for, and how repealed and future laws are marked. No such source: stop here.
2. **Sample.** Fetcher and parser for about 20 laws, short and long, old and new, returning a `Law`
   (`common/law_model.py`). Whatever the parser does not know is refused, never guessed.
3. **Draft.** Add the files above, with `ready: false`. Push to `main` as usual: the published countries do not change.
4. **Fill.** Convert in batches, each a commit. Count what is missing and why.
5. **Publish.** When the list below is done, set `ready: true` and push. Setting it back hides the country again.

## Before publishing

- [ ] Every page passed the word check against its source
- [ ] The laws in force are all there, or the index page says what is missing
- [ ] Laws that are repealed or not yet in force are left out or labelled
- [ ] Source, licence and "not an official version" are on every page
- [ ] Interface, dates and text direction are in the country's language, read by someone who speaks it
- [ ] Laws, regulations, municipal law and the country's other collections are there, or the index page says which are not
- [ ] A few pages compared by eye with the official text
- [ ] Phone, dark mode, search and menu checked

## To do: build each country separately

The whole site is built at once today: about 12,500 pages for Israel, in a few minutes. With more large countries that
becomes slow, and a change in one country rebuilds them all. Build and publish each country on its own, and only the
one that changed. The pages stay static, with no server-side rendering.

- At the latest before the second large country: each country then has its own
  folder in the bucket.
- To work out: what the countries share (home page, menu, styles, the list of laws for the search by name), the
  full-text search, whose index is one for the whole site now, and links and redirects between countries.

## Search engines

The site is open to them since 2026-12-30, by the owner's decision: the home page, the pages about the site and every published
country. Closed by `noindex` and left out of `sitemap.xml`: drafts, pages with `missing_text`, and the search page. A country opens
by itself when it gets `ready`. `/site-map` (`site/scripts/site-map.js`) has a plain link to every text, since the lists of the large
collections are drawn in the browser.

What the build does for them, for every country:

- **Pages of groups** (`site/scripts/groups.js`): give a collection `groups` in the country's file, as Israel's have, and each town,
  subject or party gets a page of ordinary links. It is linked from the page of the collection and from each of its texts.
- **Titles** (`site/scripts/titles.js`): two texts of one name need `apart` in `site/scripts/countries/<country>.js`, such as the year.
  The name of the site is added only to short titles. The heading on the page is always the one of the source.
- **Descriptions**: `summary` in `site/scripts/describe.js` writes them from the headings of the sections.
- **Size**: Google reads 2 MB of a page. `text-pages.js` puts the end of a longer text also on a page `<id>-2`, and `quote-head.js`
  stops the build at any other page over 1.9 MB. The pages of texts are written after Docusaurus has ended (`postbuild` in
  `site/package.json`), because both together need more memory than a 16 GB machine has.
- **Search** (`site/scripts/search-index.js`): one index for each country. If there is too little memory for it, give some collections
  `searchIndex` in the country's file, as Germany's have: they get an index of their own.
- **Site map** (`site/scripts/split-sitemap.js`): `sitemap.xml` is an index with a file for each collection of each country.
