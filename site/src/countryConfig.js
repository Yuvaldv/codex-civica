// Per-instance jurisdiction config, keyed by the docs route prefix.
// Adding a new country/subdivision (e.g. laws/uk/scotland/ -> /laws/scotland)
// means adding one entry to countries.json — no other file should hardcode a country name.
//
// `ready: false` keeps a country's pages reachable by address, for review, but out of the
// menus, the home page, the search and the sitemap, and tells search engines not to list them.
import COUNTRIES from './countries.json';

export {COUNTRIES};

// Matches a doc permalink (or any /laws/-containing path) to its country
// config. Not anchored to the start: metadata.permalink includes the site's
// baseUrl (e.g. /codex-civica/laws/israel/2000001), which varies by deploy
// target, so this looks for the prefix anywhere in the path instead of
// re-deriving baseUrl here. Each instance's own root doc (slug: '/')
// permalinks to the bare prefix with no trailing slash (.../laws/israel,
// not .../laws/israel/) -- match that with endsWith.
export function countryForPath(pathname) {
  if (!pathname) return null;
  return COUNTRIES.find(c => isUnder(pathname, c.pathPrefix) || collectionOf(pathname, c) !== 'laws') || null;
}

const isUnder = (pathname, prefix) => pathname.endsWith(prefix.slice(0, -1)) || pathname.includes(prefix);

// Which of a country's collections a page is in: 'laws', or the name of another one in countries.json.
export function collectionOf(pathname, country) {
  return ['regulations', 'extension-orders', 'treaties', 'municipal'].find(c => country?.[c] && isUnder(pathname, country[c].pathPrefix)) ?? 'laws';
}
