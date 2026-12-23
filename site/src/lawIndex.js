// Law names: loading the shared list, grouping it, and finding a law by name.

import COUNTRIES from './countries.json';

let index;
export function loadLaws() {
  index ||= import('./generated/lawIndex.json').then(m => m.default);
  return index;
}

// The laws of the countries that are published; see countries.json.
const ready = new Set(COUNTRIES.filter(country => country.ready).map(country => country.key));
export const loadReadyLaws = () => loadLaws().then(laws => laws.filter(law => ready.has(law.country)));

let regulations;
export function loadRegulations() {
  regulations ||= import('./generated/regulationIndex.json').then(m => fullRegulations(m.default));
  return regulations;
}

export const fullRegulations = ({categories, kinds, ended, laws}) =>
  laws.map(([id, name, year, category, kind, enabling, temporary, end]) => ({
    id, country: 'israel', regulation: true, name, year, category: categories[category], kind: kinds[kind],
    enabling: enabling ? enabling.split(' ') : [], temporary: Boolean(temporary), ended: ended[end],
  }));

let municipal;
export function loadMunicipal() {
  municipal ||= import('./generated/municipalIndex.json').then(({default: {authorities, categories, laws}}) =>
    laws.map(([id, name, year, a, c, temporary]) => {
      const [authority, authorityType, district] = authorities[a];
      return {
        id, country: 'israel', municipal: true, name, year, category: categories[c],
        authority, authorityType, district, temporary: Boolean(temporary),
      };
    }));
  return municipal;
}

// Orders whose file has no reliable text have no page here: `url` leads to the official file.
let extensionOrders;
export function loadExtensionOrders() {
  extensionOrders ||= import('./generated/extensionOrderIndex.json').then(m => m.default);
  return extensionOrders;
}

// Most treaties are scans: their `url` leads to the official file.
let treaties;
export function loadTreaties() {
  treaties ||= import('./generated/treatyIndex.json').then(m => m.default);
  return treaties;
}

export const GROUPINGS = {
  israel: {category: 'נושא', year: 'שנה', ministry: 'משרד'},
  england: {}, // few enough for one list
};

// The register names no ministry for a regulation.
export const REGULATION_GROUPINGS = {category: 'נושא', year: 'שנה'};

export const EXTENSION_ORDER_GROUPINGS = {category: 'נושא', year: 'שנה'};

export const TREATY_GROUPINGS = {party: 'מדינה או ארגון', category: 'נושא', year: 'שנת חתימה'};

export const MUNICIPAL_GROUPINGS = {authority: 'רשות מקומית', category: 'נושא', year: 'שנה', district: 'מחוז'};

export function groupLaws(laws, by) {
  const groups = new Map();
  for (const law of laws) {
    // An extension order may have several subjects.
    for (const key of [by ? law[by] ?? 'ללא שיוך' : 'All Acts'].flat().map(String)) {
      if (!groups.has(key)) groups.set(key, []);
      groups.get(key).push(law);
    }
  }
  for (const list of groups.values()) list.sort((a, b) => a.name.localeCompare(b.name, 'he'));
  return [...groups].sort(([a], [b]) => (by === 'year' ? b - a : a.localeCompare(b, 'he')));
}

export const lawPath = law =>
  law.url ?? `/${law.collection ?? (law.municipal ? 'municipal' : law.regulation ? 'regulations' : 'laws')}/${law.country}/${law.id}`;

// Vowel points and quote marks are dropped, so תשל"ז, תשל״ז and תשלז are one word.
// A doubled yod or vav counts as one: קריית and קרית, תקווה and תקוה.
export function words(text) {
  return text
    .toLowerCase()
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

// What people call a subject, when it is not the ministry's name for it.
const ALSO = {
  'בעלי חיים': 'כלבים חתולים',
  'הוצאת אשפה': 'זבל פסולת',
  'מודעות ושלטים': 'שילוט',
  'חניה': 'חניית רכב',
  'פתיחת בתי עסק וסגירתם': 'שעות פתיחה עסקים',
  'שמירת הסדר והנקיון': 'ניקיון',
};
const subjectText = category => `${category} ${ALSO[category] ?? ''}`;

// A parking bylaw may not say "חניה", and one of a union of towns may not name the town.
const lawText = law => (law.municipal ? `${law.name} ${subjectText(law.category)} ${law.authority}` : law.name);

export function findByName(laws, query) {
  const wanted = words(query);
  if (!wanted.length) return [];
  const found = [];
  for (const law of laws) {
    const name = (law.words ||= words(lawText(law)));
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
