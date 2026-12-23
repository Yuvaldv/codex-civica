# Adding a country while the site is live

A country is either a draft or published. The switch is `ready` in `site/src/countries.json`.

| | `ready: false` | `ready: true` |
|---|---|---|
| Pages reachable by address | yes, with a "Draft" notice | yes |
| Navbar, home page, search | no | yes |
| Sitemap | no | yes |
| Search engines | `noindex` | listed |

Today: Israel is published, England is a draft. Drafts are public to anyone who has the address, so nothing
that must stay private belongs in one.

## Stages

1. **Source.** Official or reliable, machine-readable, and free to republish. Write down the licence, the
   credit it asks for, and how repealed and future laws are marked. No such source: stop here.
2. **Sample.** Fetcher and parser for about 20 laws, short and long, old and new, returning a `Law`
   (`common/law_model.py`). Whatever the parser does not know is refused, never guessed.
3. **Draft.** Add the country to `countries.json` with `ready: false`, and its folder to
   `site/docusaurus.config.ts` and `site/scripts/generate-law-index.js`. Push to `main` as usual: the
   published countries do not change.
4. **Fill.** Convert in batches, each a commit. Count what is missing and why.
5. **Publish.** When the list below is done, set `ready: true` and push. Setting it back hides the country again.

## Before publishing

- [ ] Every page passed the word check against its source
- [ ] The laws in force are all there, or the index page says what is missing
- [ ] Laws that are repealed or not yet in force are left out or labelled
- [ ] Source, licence and "not an official version" are on every page
- [ ] Interface, dates and text direction are in the country's language
- [ ] A few pages compared by eye with the official text
- [ ] Phone, dark mode, search and menu checked
- [ ] The site stays under GitHub Pages' 1 GB
