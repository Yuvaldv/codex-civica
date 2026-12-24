#!/usr/bin/env node
// Writes src/generated/: lawIndex.json, regulationIndex.json, municipalIndex.json, extensionOrderIndex.json and
// treatyIndex.json (one entry per text, for the lists and search by name) and upcoming.json.
'use strict';

const fs = require('fs');
const path = require('path');
const matter = require('gray-matter');
const {describeLaw, describeRegulation, describeBylaw, describeExtensionOrder, describeTreaty} = require('./law-meta');
const {futureStart} = require('./future-notes');

const SOURCES = {israel: '../../laws/israel', england: '../../laws/uk/england'};
const OUT = path.resolve(__dirname, '../src/generated');

// Provisions of a law that start on a later day: {day: [{title, anchor}]}
function futureSections(content) {
  const days = {};
  let section = {title: null, anchor: null};
  for (const line of content.split('\n')) {
    const heading = line.match(/^#+ (.*?)\s*<span id="([^"]+)" \/>/);
    if (heading) section = {title: heading[1].replace(/<[^>]*>|\*\*/g, '').replace(/\[(.*?)\]\([^)]*\)/g, '$1').replace(/\\(.)/g, '$1').trim(), anchor: heading[2]};
    for (const [, note] of line.matchAll(/<small>(.*?)<\/small>/g)) {
      const day = futureStart(note.replace(/\[((?:\\.|[^\]\\])*)\]\([^)]*\)/g, '$1'));
      if (!day) continue;
      days[day] ||= [];
      if (!days[day].some(s => s.anchor === section.anchor)) days[day].push(section);
    }
  }
  return days;
}

const laws = [];
const upcoming = [];
for (const [country, dir] of Object.entries(SOURCES)) {
  const root = path.resolve(__dirname, dir);
  for (const file of fs.readdirSync(root).sort()) {
    if (!file.endsWith('.md') || file === 'index.md') continue;
    const {data, content} = matter(fs.readFileSync(path.join(root, file), 'utf8'));
    const {name, year, category, ministry, notYet, ended} = describeLaw(country, data, content);
    laws.push({id: file.slice(0, -3), country, name, year, category, ministry, ...(notYet && {notYet}), ...(ended && {ended: ended.label})});
    if (country !== 'israel') continue;
    if (notYet) upcoming.push({day: notYet.from, id: file.slice(0, -3), name, partly: notYet.partly, sections: null});
    for (const [day, sections] of Object.entries(futureSections(content))) {
      upcoming.push({day, id: file.slice(0, -3), name, sections});
    }
  }
}

const regulations = [];
const regulationsDir = path.resolve(__dirname, '../../regulations/israel');
for (const file of fs.readdirSync(regulationsDir).sort()) {
  if (!file.endsWith('.md') || file === 'index.md' || file === 'page.md') continue;
  const {data, content} = matter(fs.readFileSync(path.join(regulationsDir, file), 'utf8'));
  const {name, year, kind, category, enabling, temporary, ended} = describeRegulation(data, content);
  regulations.push({
    id: file.slice(0, -3), country: 'israel', regulation: true, name, year, kind, category, enabling,
    ...(temporary && {temporary}), ...(ended && {ended: ended.label}),
  });
}
regulations.sort((a, b) => a.name.localeCompare(b.name, 'he'));

// There are thousands of these and of the bylaws: each subject and town is written once, and
// entries point to it. src/lawIndex.js turns them back into full entries.
const place = (list, value) => {
  const key = JSON.stringify(value);
  const at = list.findIndex(v => JSON.stringify(v) === key);
  return at >= 0 ? at : list.push(value) - 1;
};
const compact = {categories: [], kinds: [], ended: [], laws: []};
for (const {id, name, year, kind, category, enabling, temporary, ended} of regulations) {
  compact.laws.push([
    id, name, year, place(compact.categories, category), place(compact.kinds, kind), enabling.join(' '), temporary ? 1 : 0,
    ended ? place(compact.ended, ended) : -1,
  ]);
}

const municipal = {authorities: [], categories: [], laws: []};
const municipalDir = path.resolve(__dirname, '../../municipal/israel');
for (const file of fs.readdirSync(municipalDir).sort()) {
  if (!/^\d+\.md$/.test(file)) continue;
  const law = describeBylaw(matter(fs.readFileSync(path.join(municipalDir, file), 'utf8')).data);
  municipal.laws.push([
    file.slice(0, -3), law.name, law.year,
    place(municipal.authorities, [law.authority, law.authorityType, law.district]),
    place(municipal.categories, law.category), law.temporary ? 1 : 0,
  ]);
}
municipal.laws.sort((a, b) => a[1].localeCompare(b[1], 'he'));

const orders = [];
const ordersDir = path.resolve(__dirname, '../../extension-orders/israel');
const addOrder = (id, data, url) => {
  const {name, year, subjects, ended} = describeExtensionOrder(data);
  orders.push({
    id, country: 'israel', collection: 'extension-orders', name, year, category: subjects,
    ...(ended && {ended: ended.label}), ...(url && {url}),
  });
};
for (const file of fs.readdirSync(ordersDir)) {
  if (!file.endsWith('.md') || file === 'index.md' || file === 'page.md') continue;
  addOrder(file.slice(0, -3), matter(fs.readFileSync(path.join(ordersDir, file), 'utf8')).data);
}
for (const order of JSON.parse(fs.readFileSync(path.join(ordersDir, 'without-text.json'), 'utf8'))) addOrder(order.id, order, order.url);
orders.sort((a, b) => (b.year ?? 0) - (a.year ?? 0) || a.name.localeCompare(b.name, 'he'));

// A treaty in several scans is listed once for each file.
const treaties = [];
const treatiesDir = path.resolve(__dirname, '../../treaties/israel');
const addTreaty = (id, data, url, part = '') => {
  const {name, year, subject, party, number} = describeTreaty(data);
  treaties.push({
    id, country: 'israel', collection: 'treaties', name: name + part, year,
    ...(subject && {category: subject}), ...(party && {party}), ...(number && {number}), ...(url && {url}),
  });
};
for (const file of fs.readdirSync(treatiesDir)) {
  if (!file.endsWith('.md') || file === 'index.md' || file === 'page.md') continue;
  addTreaty(file.slice(0, -3), matter(fs.readFileSync(path.join(treatiesDir, file), 'utf8')).data);
}
for (const treaty of JSON.parse(fs.readFileSync(path.join(treatiesDir, 'without-text.json'), 'utf8'))) {
  treaty.files.forEach((url, i, all) => addTreaty(all.length > 1 ? `${treaty.id}-${i + 1}` : treaty.id, treaty, url,
    all.length > 1 ? ` (קובץ ${i + 1} מתוך ${all.length})` : ''));
}
treaties.sort((a, b) => (b.number ?? 0) - (a.number ?? 0) || a.name.localeCompare(b.name, 'he', {numeric: true}));

upcoming.sort((a, b) => a.day.localeCompare(b.day) || a.name.localeCompare(b.name, 'he'));
fs.mkdirSync(OUT, {recursive: true});
fs.writeFileSync(path.join(OUT, 'lawIndex.json'), JSON.stringify(laws));
fs.writeFileSync(path.join(OUT, 'regulationIndex.json'), JSON.stringify(compact));
fs.writeFileSync(path.join(OUT, 'municipalIndex.json'), JSON.stringify(municipal));
fs.writeFileSync(path.join(OUT, 'extensionOrderIndex.json'), JSON.stringify(orders));
fs.writeFileSync(path.join(OUT, 'treatyIndex.json'), JSON.stringify(treaties));
fs.writeFileSync(path.join(OUT, 'upcoming.json'), JSON.stringify(upcoming));
console.log(`[generate-law-index] ${laws.length} laws, ${regulations.length} regulations, ${municipal.laws.length} bylaws, ${orders.length} extension orders, ${treaties.length} treaty files, ${upcoming.length} upcoming entries`);
