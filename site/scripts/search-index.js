#!/usr/bin/env node
// Runs after the build: a search index for each published country, in build/pagefind/<country>. Each one is in the
// language of its country, and a reader loads only the one they search. Collections with a `searchIndex` in the country's
// file have an index of their own, in build/pagefind/<country>-<searchIndex>: a very large one needs more memory than there is.
'use strict';

const path = require('path');
const {spawnSync} = require('child_process');
const COUNTRIES = require('../src/countries');

for (const {key, lang, collections} of COUNTRIES.filter(country => country.ready)) {
  const indexes = {};
  for (const {path: folder, searchIndex} of Object.values(collections)) (indexes[searchIndex ? `${key}-${searchIndex}` : key] ??= []).push(folder);
  for (const [name, folders] of Object.entries(indexes)) {
    const glob = folders.length > 1 ? `{${folders.join(',')}}/*.html` : `${folders[0]}/*.html`;
    const {status} = spawnSync('npx', ['pagefind', '--site', 'build', '--glob', glob,
      '--force-language', lang, '--output-path', path.join('build', 'pagefind', name)], {stdio: 'inherit', cwd: path.resolve(__dirname, '..')});
    if (status !== 0) process.exit(status ?? 1); // null: ended by the system, for want of memory
  }
}
