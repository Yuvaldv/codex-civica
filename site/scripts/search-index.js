#!/usr/bin/env node
// Runs after the build: a search index for each published country, in build/pagefind/<country>. Each one is in the
// language of its country, and a reader loads only the one they search.
'use strict';

const path = require('path');
const {spawnSync} = require('child_process');
const COUNTRIES = require('../src/countries');

for (const {key, lang, collections} of COUNTRIES.filter(country => country.ready)) {
  const folders = Object.values(collections).map(({path: folder}) => folder);
  const {status} = spawnSync('npx', ['pagefind', '--site', 'build', '--glob', `{${folders.join(',')}}/*.html`,
    '--force-language', lang, '--output-path', path.join('build', 'pagefind', key)], {stdio: 'inherit', cwd: path.resolve(__dirname, '..')});
  if (status) process.exit(status);
}
