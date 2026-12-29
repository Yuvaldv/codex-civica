// Every country, in the order of the menus. One file describes each: its language, whether it is published
// (`ready`), and its collections with the words that belong to them. The words of the interface itself, which
// all countries of one language share, are in ../words. See pipeline/ADDING_A_COUNTRY.md.
//
// `ready: false` keeps a country's pages reachable by address, for review, but out of the
// menus, the home page, the search and the sitemap, and tells search engines not to list them.
//
// `noindex: true` publishes a country, but still tells search engines not to list it.
//
// Read by the browser code, docusaurus.config.ts and the scripts, so it is CommonJS.
'use strict';

module.exports = [
  require('./israel.json'),
  require('./england.json'),
  require('./germany.json'),
];
