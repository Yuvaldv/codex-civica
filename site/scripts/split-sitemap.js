// After the build: divides sitemap.xml into a file for each collection of each country, with sitemap.xml as their index.
// One file may hold 50,000 addresses, and Search Console shows separately how much of each file is in the index.
'use strict';

const fs = require('fs');
const path = require('path');
const COUNTRIES = require('../src/countries');

const BUILD = path.resolve(__dirname, '../build');
const FILE = path.join(BUILD, 'sitemap.xml');
const PER_FILE = 45_000;

const xml = fs.readFileSync(FILE, 'utf8');
const [head] = xml.match(/^[\s\S]*?<urlset[^>]*>/);
const [, site] = xml.match(/<loc>(https:\/\/[^/<]*)/);
const folders = COUNTRIES.flatMap(({collections}) => Object.values(collections).map(({path: folder}) => folder));
const known = new Set([...xml.matchAll(/<loc>([^<]*)<\/loc>/g)].map(([, url]) => url));

const parts = new Map();
const add = (part, item) => parts.set(part, [...(parts.get(part) ?? []), item]);
const files = {};
const pagesIn = folder => (files[folder] ??= new Set(fs.existsSync(path.join(BUILD, folder)) ? fs.readdirSync(path.join(BUILD, folder)) : []));
for (const [item, url] of xml.matchAll(/<url><loc>([^<]*)<\/loc>[\s\S]*?<\/url>/g)) {
  const address = url.slice(site.length + 1);
  const folder = folders.find(f => address === f || address.startsWith(`${f}/`));
  const [collection, country] = folder?.split('/') ?? [];
  const part = folder ? `${country}-${collection}` : 'site';
  (parts.get(part) ?? parts.set(part, []).get(part)).push(item);
  // The second page of a very long text; see scripts/text-pages.js.
  if (folder && !known.has(`${url}-2`) && pagesIn(folder).has(`${address.slice(folder.length + 1)}-2.html`)) add(part, item.replace(url, `${url}-2`));
}

fs.mkdirSync(path.join(BUILD, 'sitemaps'), {recursive: true});
const made = [];
for (const [part, items] of parts) {
  for (let i = 0; i * PER_FILE < items.length; i++) {
    const name = `sitemaps/${part}${i ? `-${i + 1}` : ''}.xml`;
    fs.writeFileSync(path.join(BUILD, name), `${head}${items.slice(i * PER_FILE, (i + 1) * PER_FILE).join('')}</urlset>`);
    made.push(name);
  }
}
fs.writeFileSync(FILE, `<?xml version="1.0" encoding="UTF-8"?><sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">${
  made.map(name => `<sitemap><loc>${site}/${name}</loc></sitemap>`).join('')}</sitemapindex>`);
console.log(`${made.length} site map files: ${[...parts].map(([part, {length}]) => `${part} ${length}`).join(', ')}`);
