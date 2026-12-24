// Finds, for each law, the words that lead to its booklets in the search of the official gazette, and writes them to
// data/gazette/israel.json: {law id: words}. A law that the search does not find is written as null.
// node gazette_search.js        looks only for laws that are not in the file yet (needs Playwright)
const fs = require('fs');
const path = require('path');
const {chromium} = require('playwright');

const ROOT = path.resolve(__dirname, '../..');
const OUT = path.join(ROOT, 'data/gazette/israel.json');
const SEARCH = 'https://www.gov.il/he/departments/dynamiccollectors/gazette-official?skip=0&FolderType=1&DocSummary=';
const TOO_MANY = 60; // a shorter name that finds more than this is the name of something else as well

function phrasings(title) {
  const full = title.replace(/\s*\[[^\]]*\]/g, '').replace(/״/g, '"').replace(/,?\s*ה?תש[א-ת]*["'][א-ת][-–—]\d{4}\s*$/, '').trim();
  const short = full.replace(/^(חוק|פקודת)\s+/, '').split(/\s*\(/)[0];
  return [...new Set([full, full.replace(/^חוק[-־–]יסוד:\s*/, 'יסוד: '), short])].filter(Boolean);
}

async function count(page, words) {
  await page.goto('about:blank');
  await page.goto(SEARCH + encodeURIComponent(words), {waitUntil: 'commit'});
  const has = (source, timeout) => page.waitForFunction(s => new RegExp(s).test(document.body?.innerText ?? ''), source, {timeout})
    .then(() => true, () => false);
  if (!await has('תוצאות|תוצאה', 20000)) throw new Error('no answer');
  // "No results" also shows for a moment before the results come.
  if (!await has('\\d+ תוצאות|תוצאה אחת|1 תוצאה', 4500)) return 0;
  return Number((await page.evaluate(() => document.body.innerText)).match(/(\d+) תוצאות/)?.[1] ?? 1);
}

(async () => {
  const found = fs.existsSync(OUT) ? JSON.parse(fs.readFileSync(OUT, 'utf8')) : {};
  const folder = path.join(ROOT, 'laws/israel');
  const left = fs.readdirSync(folder).filter(f => /^\d+\.md$/.test(f)).map(f => f.slice(0, -3)).filter(id => !(id in found));
  const browser = await chromium.launch();
  const save = () => {
    fs.mkdirSync(path.dirname(OUT), {recursive: true});
    fs.writeFileSync(OUT, `{\n${Object.keys(found).sort().map(id => `${JSON.stringify(id)}: ${JSON.stringify(found[id])}`).join(',\n')}\n}\n`);
  };
  let failed = 0;
  await Promise.all(Array.from({length: 6}, async () => {
    const page = await browser.newPage();
    await page.route(/\.(png|jpg|svg|woff2?|css)(\?|$)|googletag|analytics|gbqofs/, route => route.abort());
    for (let id; (id = left.shift());) {
      const title = JSON.parse(fs.readFileSync(path.join(folder, `${id}.md`), 'utf8').match(/^title_he: (".*")$/m)[1]);
      try {
        let words = null;
        for (const [i, phrase] of phrasings(title).entries()) {
          const n = await count(page, phrase);
          if (n && (i === 0 || n <= TOO_MANY)) { words = phrase; break; }
        }
        found[id] = words;
      } catch { failed++; }
      if (left.length % 50 === 0) { save(); console.log(left.length, 'left'); }
    }
  }));
  save();
  console.log(`${Object.values(found).filter(Boolean).length} of ${Object.keys(found).length} laws found, ${failed} failed`);
  await browser.close();
})();
