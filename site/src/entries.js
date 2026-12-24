// The lists of texts, as they are kept in src/generated: a word that many entries share, such as a subject or
// a town, is written once. Read by the browser code and the scripts.
'use strict';

function pack(entries) {
  const keys = [...new Set(entries.flatMap(Object.keys))];
  const shared = {};
  for (const key of keys) {
    const values = entries.map(e => e[key]).filter(v => v !== undefined);
    const different = new Set(values);
    if (values.every(v => typeof v === 'string') && different.size < values.length / 2) shared[key] = [...different];
  }
  const places = Object.fromEntries(Object.entries(shared).map(([key, list]) => [key, new Map(list.map((v, i) => [v, i]))]));
  return {
    keys, shared,
    rows: entries.map(e => keys.map(key => (e[key] === undefined ? null : shared[key] ? places[key].get(e[key]) : e[key]))),
  };
}

const unpack = ({keys, shared, rows}) => rows.map(row => {
  const entry = {};
  keys.forEach((key, i) => {
    if (row[i] !== null) entry[key] = shared[key] ? shared[key][row[i]] : row[i];
  });
  return entry;
});

module.exports = {pack, unpack};
