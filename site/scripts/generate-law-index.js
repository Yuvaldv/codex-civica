#!/usr/bin/env node
// Writes src/generated/<country>/: a list of the texts of each collection, for the menus, the filters and the
// search by name, and upcoming.json where the sources say which provisions start later.
'use strict';

const fs = require('fs');
const path = require('path');
const matter = require('gray-matter');
const COUNTRIES = require('../src/countries');
const {pack} = require('../src/entries');

const ROOT = path.resolve(__dirname, '../..');
const OUT = path.resolve(__dirname, '../src/generated');

const textsIn = folder => fs.readdirSync(folder).sort()
  .filter(file => file.endsWith('.md') && file !== 'index.md' && file !== 'page.md')
  .map(file => ({id: file.slice(0, -3), ...matter(fs.readFileSync(path.join(folder, file), 'utf8'))}));

// Texts that have no page here because no reliable text was found; their links lead to the official file.
// One in several files is listed once for each.
function withoutText(folder, partOf) {
  const file = path.join(folder, 'without-text.json');
  if (!fs.existsSync(file)) return [];
  return JSON.parse(fs.readFileSync(file, 'utf8')).flatMap(data => (data.files ?? [data.url]).map((url, i, all) => (
    {id: all.length > 1 ? `${data.id}-${i + 1}` : data.id, data, content: '', url, part: all.length > 1 ? partOf(i + 1, all.length) : ''})));
}

/** What the lists of a collection show or look for, and nothing else: the browser loads all of it. */
function shownKeys({menu, filter, alsoFind = []}) {
  const keys = [...Object.keys(menu.by), ...Object.keys(filter.fields), ...filter.details, ...alsoFind];
  if ('law' in filter.fields) keys.push('enabling');
  return ['year', ...keys].filter(key => !['law', 'status', 'text'].includes(key)); // worked out in src/lawIndex.js
}

function listOf(country, name) {
  const collection = country.collections[name];
  const {describe, sort, partOf} = require(`./countries/${country.key}`)[name];
  const folder = path.join(ROOT, collection.files ?? collection.path);
  const texts = [...textsIn(folder), ...withoutText(folder, partOf)].map(text => ({text, law: describe(text.data, text.content)}));
  if (sort) texts.sort((a, b) => sort({...a.law, name: a.law.name + (a.text.part ?? '')}, {...b.law, name: b.law.name + (b.text.part ?? '')}));
  return texts.map(({text: {id, data, url, part = ''}, law}) => {
    const entry = {id, name: law.name + part};
    for (const key of shownKeys(collection)) {
      const value = key === 'category' && law.subjects ? law.subjects : law[key];
      if (value !== null && value !== undefined && value !== '') entry[key] = value;
    }
    if (law.temporary) entry.temporary = true;
    if (law.notYet) entry.notYet = law.notYet;
    if (law.ended) entry.ended = law.ended.label;
    if (data.missing_text) entry.missing = true;
    if (url) entry.url = url;
    return entry;
  });
}

const made = {};
/** The lists of a country: {laws: [...], regulations: [...]} */
const lists = country => (made[country.key] ||= Object.fromEntries(Object.keys(country.collections).map(name => [name, listOf(country, name)])));

function upcomingIn(country) {
  const {describe, futureSections} = require(`./countries/${country.key}`).laws;
  if (!futureSections) return null;
  const upcoming = [];
  for (const {id, data, content} of textsIn(path.join(ROOT, country.collections.laws.files ?? country.collections.laws.path))) {
    const {name, notYet} = describe(data, content);
    if (notYet) upcoming.push({day: notYet.from, id, name, partly: notYet.partly, sections: null});
    for (const [day, sections] of Object.entries(futureSections(content))) upcoming.push({day, id, name, sections});
  }
  return upcoming.sort((a, b) => a.day.localeCompare(b.day) || a.name.localeCompare(b.name, country.lang));
}

module.exports = {lists};

if (require.main === module) {
  fs.rmSync(OUT, {recursive: true, force: true});
  for (const country of COUNTRIES) {
    const folder = path.join(OUT, country.key);
    fs.mkdirSync(folder, {recursive: true});
    const all = lists(country);
    for (const [name, entries] of Object.entries(all)) fs.writeFileSync(path.join(folder, `${name}.json`), JSON.stringify(pack(entries)));
    const upcoming = upcomingIn(country);
    if (upcoming) fs.writeFileSync(path.join(folder, 'upcoming.json'), JSON.stringify(upcoming));
    console.log(`[generate-law-index] ${country.key}: ${Object.entries(all).map(([name, {length}]) => `${length} ${name}`).join(', ')}${upcoming ? `, ${upcoming.length} upcoming entries` : ''}`);
  }
}
