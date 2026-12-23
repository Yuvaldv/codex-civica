#!/usr/bin/env node
// Writes src/generated/lawIndex.json: one entry per law, for the law lists and search by name.
'use strict';

const fs = require('fs');
const path = require('path');
const matter = require('gray-matter');
const {describeLaw} = require('./law-meta');

const SOURCES = {israel: '../../laws/israel', england: '../../laws/uk/england'};
const OUT = path.resolve(__dirname, '../src/generated/lawIndex.json');

const laws = [];
for (const [country, dir] of Object.entries(SOURCES)) {
  const root = path.resolve(__dirname, dir);
  for (const file of fs.readdirSync(root).sort()) {
    if (!file.endsWith('.md') || file === 'index.md') continue;
    const {data, content} = matter(fs.readFileSync(path.join(root, file), 'utf8'));
    const {name, year, category, ministry} = describeLaw(country, data, content);
    laws.push({id: file.slice(0, -3), country, name, year, category, ministry});
  }
}
fs.mkdirSync(path.dirname(OUT), {recursive: true});
fs.writeFileSync(OUT, JSON.stringify(laws));
console.log(`[generate-law-index] ${laws.length} laws`);
