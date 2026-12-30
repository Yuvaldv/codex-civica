// Fetches single documents of the Bundesgesetzblatt from the archive of its publisher, https://www.bgbl.de, for
// treaties of which the other source has not all pages. One at a time, with a pause; what is there is not fetched again.
//
//   python pipeline/germany/archive.py --list | NODE_PATH=$(npm root -g) node pipeline/germany/archive.js <folder>
'use strict';

const fs = require('fs');
const path = require('path');
const {chromium} = require('playwright');

const START = 'https://www.bgbl.de/xaver/bgbl/start.xav?startbk=Bundesanzeiger_BGBl&jumpTo=';
const PAUSE = 10000;

async function fetchOne(browser, name) {
  const page = await browser.newPage();
  try {
    let url = null;
    page.on('response', r => { if (r.url().includes('media.xav/') && r.status() === 302) url ??= r.url(); });
    await page.goto(START + name, {timeout: 60000});
    for (let i = 0; i < 60 && !url; i++) await page.waitForTimeout(300);
    if (!url) return ['not found'];
    if (!decodeURIComponent(url).split('?')[0].endsWith(name)) return ['another document'];
    const data = await page.evaluate(async address => {
      const blob = await (await fetch(address)).blob();
      return new Promise(done => {
        const reader = new FileReader();
        reader.onload = () => done(reader.result.split(',')[1]);
        reader.readAsDataURL(blob);
      });
    }, url);
    const pdf = Buffer.from(data, 'base64');
    return pdf.subarray(0, 4).toString() === '%PDF' ? [null, pdf] : ['no PDF'];
  } finally {
    await page.close();
  }
}

(async () => {
  const folder = process.argv[2];
  fs.mkdirSync(folder, {recursive: true});
  const browser = await chromium.launch();
  let failed = 0;
  for (const line of fs.readFileSync(0, 'utf8').trim().split('\n')) {
    const [ident, name] = line.split(' ');
    const file = path.join(folder, `${ident}.pdf`);
    if (fs.existsSync(file)) continue;
    let error, pdf;
    try { [error, pdf] = await fetchOne(browser, name); } catch (e) { error = String(e).slice(0, 120); }
    if (error) { console.log('NOT FETCHED', ident, name, error); failed += 1; }
    else { fs.writeFileSync(`${file}.part`, pdf); fs.renameSync(`${file}.part`, file); console.log('ok', ident, pdf.length); }
    if (failed > 40) { console.log('too many failures: stopped'); break; }
    await new Promise(done => setTimeout(done, PAUSE));
  }
  await browser.close();
})();
