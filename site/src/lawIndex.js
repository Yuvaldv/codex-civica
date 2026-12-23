// Law names: loading the shared list, grouping it, and finding a law by name.

let index;
export function loadLaws() {
  index ||= import('./generated/lawIndex.json').then(m => m.default);
  return index;
}

let regulations;
export function loadRegulations() {
  regulations ||= import('./generated/regulationIndex.json').then(m => m.default);
  return regulations;
}

export const GROUPINGS = {
  israel: {category: 'נושא', year: 'שנה', ministry: 'משרד'},
  england: {}, // few enough for one list
};

// The register names no ministry for a regulation.
export const REGULATION_GROUPINGS = {category: 'נושא', year: 'שנה'};

export function groupLaws(laws, by) {
  const groups = new Map();
  for (const law of laws) {
    const key = by ? String(law[by] ?? 'ללא שיוך') : 'All Acts';
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key).push(law);
  }
  for (const list of groups.values()) list.sort((a, b) => a.name.localeCompare(b.name, 'he'));
  return [...groups].sort(([a], [b]) => (by === 'year' ? b - a : a.localeCompare(b, 'he')));
}

export const lawPath = law => `/${law.regulation ? 'regulations' : 'laws'}/${law.country}/${law.id}`;

// Vowel points and quote marks are dropped, so תשל"ז, תשל״ז and תשלז are one word.
export function words(text) {
  return text
    .toLowerCase()
    .replace(/[\u0591-\u05bd\u05bf-\u05c7"'`׳״”“’‘]/g, '')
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
    const name = (law.words ||= words(law.name));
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
