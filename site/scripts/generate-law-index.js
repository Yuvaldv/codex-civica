#!/usr/bin/env node
// Writes src/generated/lawIndex.json: one entry per law, for the law lists and search by name.
'use strict';

const fs = require('fs');
const path = require('path');
const matter = require('gray-matter');
const {describeLaw} = require('./law-meta');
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
upcoming.sort((a, b) => a.day.localeCompare(b.day) || a.name.localeCompare(b.name, 'he'));
fs.mkdirSync(OUT, {recursive: true});
fs.writeFileSync(path.join(OUT, 'lawIndex.json'), JSON.stringify(laws));
fs.writeFileSync(path.join(OUT, 'upcoming.json'), JSON.stringify(upcoming));
console.log(`[generate-law-index] ${laws.length} laws, ${upcoming.length} upcoming entries`);
