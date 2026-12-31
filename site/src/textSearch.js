// Search inside the laws of a country, over its static Pagefind index (scripts/search-index.js).

import {words} from './lawIndex';

const loaded = {};
function load(baseUrl, name) {
  loaded[name] ||= import(/* webpackIgnore: true */ `${baseUrl}pagefind/${name}/pagefind.js`).then(async pf => {
    await pf.options({excerptLength: 30});
    return pf;
  });
  loaded[name].catch(() => { delete loaded[name]; });
  return loaded[name];
}

// Pagefind has no Hebrew stemming, so a word is also looked up behind its prefix letters.
const PREFIXES = ['ה', 'ב', 'ל', 'ו', 'מ', 'ש', 'כ', 'וה', 'שה'];
const forms = word => (/^[א-ת]/.test(word) ? [word, ...PREFIXES.map(p => p + word)] : [word]);

// For a word it does not hold, Pagefind quietly searches for a shorter one ("מ" for a word
// starting with מ). Only results for the word itself, or for words starting with it, count.
async function searchWord(pf, form, isTyped, options) {
  const known = (await pf.search(`"${form}"`, options)).results.length > 0;
  if (!known && !isTyped) return [];
  const {results} = await pf.search(form, options);
  if (known || !results.length) return results;
  const {excerpt} = await results[0].data();
  const marked = [...excerpt.matchAll(/<mark>(.*?)<\/mark>/g)].flatMap(m => words(m[1]));
  const wanted = words(form).join('');
  return marked.some(w => w.startsWith(wanted)) ? results : [];
}

async function findWord(pf, word, options) {
  const byPage = new Map();
  const searches = await Promise.all(forms(word).map(form => searchWord(pf, form, form === word, options)));
  for (const results of searches) {
    for (const r of results) {
      const known = byPage.get(r.id);
      byPage.set(r.id, {
        score: (known?.score ?? 0) + r.score,
        result: known && known.result.score >= r.score ? known.result : r,
      });
    }
  }
  return byPage;
}

// Pages of one type ("law", "regulation"; see `type` in the country file) holding every word, best first.
// A query in quotes is matched as typed.
export async function searchText(baseUrl, country, query, type) {
  const {searchIndex} = Object.values(country.collections).find(c => c.type === type) ?? {};
  const pf = await load(baseUrl, searchIndex ? `${country.key}-${searchIndex}` : country.key);
  const options = {filters: {type}};
  const exact = (await pf.search(query, options)).results;
  if (/^["״”“].*["״”“]$/.test(query.trim())) return exact;
  if (country.lang !== 'he') return exact; // Pagefind knows the forms of words in other languages

  const perWord = await Promise.all(query.replace(/["״“”]/g, '').split(/\s+/).filter(Boolean).map(w => findWord(pf, w, options)));
  if (!perWord.length) return [];
  perWord.sort((a, b) => a.size - b.size); // the rarest word gives the most telling excerpt
  const asTyped = new Map(exact.map(r => [r.id, r]));
  const found = [];
  for (const [id, {result}] of perWord[0]) {
    if (!perWord.every(pages => pages.has(id))) continue;
    const score = perWord.reduce((sum, pages) => sum + pages.get(id).score, 0);
    found.push({result: asTyped.get(id) ?? result, score: score + (asTyped.get(id)?.score ?? 0)});
  }
  return found.sort((a, b) => b.score - a.score).map(f => f.result);
}
