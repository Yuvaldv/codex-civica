// The lists of texts: loading them, grouping them, and finding a text by name.

import {countryOf} from './countryConfig';
import {unpack} from './entries';
import {wordsFor} from './words';

const place = (country, name, entries) => {
  const {path, alsoFind, synonyms} = country.collections[name];
  return entries.map(entry => ({
    ...entry, country: country.key, path: `/${path}/${entry.id}`,
    // A parking bylaw may not say "חניה", and one of a union of towns may not name the town. A subject
    // is also found by what people call it.
    ...(alsoFind && {also: alsoFind.map(key => `${entry[key] ?? ''} ${synonyms?.[entry[key]] ?? ''}`).join(' ')}),
  }));
};

const loaded = {};
/** The list of one collection, such as ('israel', 'laws'). Loaded once. */
export function loadCollection(key, name) {
  return (loaded[`${key}/${name}`] ||= import(`./generated/${key}/${name}.json`).then(m => entriesOf(key, name, m.default)));
}

/** The same, from a file of src/generated that the page already holds. */
export const entriesOf = (key, name, file) => place(countryOf(key), name, unpack(file));

/** The entries with the fields of the filter that are worked out here: the state, the enabling law, the kind of text. */
export async function loadForFilter(key, name) {
  const country = countryOf(key);
  const {filter} = country.collections[name];
  const {list, status} = wordsFor(country);
  const [entries, laws] = await Promise.all([loadCollection(key, name), 'law' in filter.fields ? loadCollection(key, 'laws') : []]);
  const names = new Map(laws.map(({id, name: law}) => [id, law]));
  const today = new Date().toISOString().slice(0, 10);
  const full = entries.map(entry => ({
    ...entry,
    ...Object.fromEntries((filter.orNone ?? []).map(field => [field, entry[field] ?? list.none])),
    status: entry.missing ? status.missing : entry.ended ?? (entry.notYet?.from > today ? status.notYet : entry.temporary ? status.temporary : undefined),
    ...(filter.text && {text: entry.url ? filter.text.file : filter.text.here}),
    ...(laws.length && {law: (entry.enabling ?? []).map(id => names.get(id))}),
    ...(filter.searchIn && {words: words(filter.searchIn.map(field => entry[field]).join(' '))}),
  }));
  return filter.byName ? full.sort((a, b) => a.name.localeCompare(b.name, country.lang)) : full;
}

export function groupLaws(laws, by, country) {
  const {none} = wordsFor(country).list;
  const groups = new Map();
  for (const law of laws) {
    // An extension order may have several subjects.
    for (const key of [law[by] ?? none].flat().map(String)) {
      if (!groups.has(key)) groups.set(key, []);
      groups.get(key).push(law);
    }
  }
  for (const list of groups.values()) list.sort((a, b) => a.name.localeCompare(b.name, country.lang));
  return [...groups].sort(([a], [b]) => (by === 'year' ? b - a : a.localeCompare(b, country.lang)));
}

/** Where a text is read: its page here, or the official file when there is none. */
export const lawPath = law => law.url ?? law.path;

// Vowel points and quote marks are dropped, so תשל"ז, תשל״ז and תשלז are one word.
// A doubled yod or vav counts as one: קריית and קרית, תקווה and תקוה. In Latin letters accents are dropped,
// so Bürger and burger are one word.
export function words(text) {
  return text
    .toLowerCase()
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .replace(/ß/g, 'ss')
    .replace(/[\u0591-\u05bd\u05bf-\u05c7"'`׳״”“’‘]/g, '')
    .replace(/י{2,}/g, 'י')
    .replace(/ו{2,}/g, 'ו')
    .split(/[^\p{L}\p{N}]+/u)
    .filter(Boolean);
}

const PREFIX = /^[והבלמשכ]{1,3}/;

// 2: the word starts this way; 1: it does after its Hebrew prefix letters (פרטיות in הפרטיות).
function matchWord(nameWord, wanted) {
  if (nameWord.startsWith(wanted)) return 2;
  const letters = nameWord.match(PREFIX)?.[0].length ?? 0;
  for (let i = 1; i <= letters; i++) if (nameWord.slice(i).startsWith(wanted)) return 1;
  return 0;
}

export function findByName(laws, query) {
  const wanted = words(query);
  if (!wanted.length) return [];
  const found = [];
  for (const law of laws) {
    const name = (law.words ||= words(`${law.name} ${law.also ?? ''}`));
    let score = 0;
    const all = wanted.every(w => {
      const best = Math.max(...name.map(n => matchWord(n, w)));
      score += best;
      return best > 0;
    });
    // Between equal matches the shorter name is the more likely one.
    if (all) found.push({law, score: score - name.length / 10});
  }
  return found.sort((a, b) => b.score - a.score).map(f => f.law);
}

// Whether each word of the query begins a word of the text. Whole-word matches first.
export function matchText(text, query) {
  const own = words(text);
  const wanted = words(query);
  if (!wanted.length || !wanted.every(w => own.some(n => matchWord(n, w)))) return 0;
  return 1 + (own[0].startsWith(wanted[0]) ? 1 : 0) + (wanted.every(w => own.includes(w)) ? 1 : 0);
}
