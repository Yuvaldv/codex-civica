// The words of the interface, one file for each language. All files have the same keys (scripts/check-words.js).
import de from './de.json';
import en from './en.json';
import he from './he.json';

export const WORDS = {de, en, he};

const all = {};
/** The words in a country's language, with those that the country words differently. */
export function wordsFor(country) {
  if (!country) return en;
  return (all[country.key] ||= Object.fromEntries(Object.entries(WORDS[country.lang])
    .map(([part, words]) => [part, country.words?.[part] ? {...words, ...country.words[part]} : words])));
}

/** say('More {many}', {many: 'laws'}) */
export const say = (text, values) => text.replace(/\{(\w+)\}/g, (_, name) => values[name]);

/** A day as the country writes it. In the mould of TextPage.jsx a mark stands for the day. */
export const formatDay = (day, country) => (String(day).startsWith('@@')
  ? day : new Date(day).toLocaleDateString(country.locale.replace('_', '-'), {timeZone: 'UTC'}));
