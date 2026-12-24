#!/usr/bin/env node
// Runs before every build: every language has the same words, and every country has a language and its files.
'use strict';

const fs = require('fs');
const path = require('path');
const COUNTRIES = require('../src/countries');

const WORDS = path.resolve(__dirname, '../src/words');
const read = lang => JSON.parse(fs.readFileSync(path.join(WORDS, `${lang}.json`), 'utf8'));
const keys = (value, at = '') => (typeof value === 'object'
  ? Object.entries(value).flatMap(([key, inner]) => keys(inner, `${at}${at && '.'}${key}`))
  : [`${at} ${(String(value).match(/\{\w+\}/g) ?? []).sort().join('')}`.trim()]); // the blanks in it count too

const problems = [];
const expected = keys(read('en'));
const languages = fs.readdirSync(WORDS).filter(f => f.endsWith('.json')).map(f => f.slice(0, -5));
for (const lang of languages) {
  const own = keys(read(lang));
  for (const key of expected.filter(k => !own.includes(k))) problems.push(`words/${lang}.json lacks "${key}"`);
  for (const key of own.filter(k => !expected.includes(k))) problems.push(`words/${lang}.json has "${key}", which en.json lacks`);
}
for (const {key, lang, collections} of COUNTRIES) {
  if (!languages.includes(lang)) problems.push(`${key}: there is no words/${lang}.json`);
  if (!fs.existsSync(path.join(__dirname, 'countries', `${key}.js`))) problems.push(`${key}: there is no scripts/countries/${key}.js`);
  for (const [name, {path: route, files}] of Object.entries(collections)) {
    const folder = path.resolve(__dirname, '../..', files ?? route);
    if (!fs.existsSync(path.join(folder, 'index.md'))) problems.push(`${key}: ${name} has no index.md in ${files ?? route}`);
  }
}
if (problems.length) {
  console.error(problems.map(p => `[check-words] ${p}`).join('\n'));
  process.exit(1);
}
console.log(`[check-words] ${languages.length} languages, ${COUNTRIES.length} countries`);
