// Opens pages of gov.il in a browser, as a visitor does, and writes the data that each page loads.
// node gov_page.js <folder> <page> ...   ->   <folder>/<page>.json      (needs Playwright)
const fs = require('fs');
const path = require('path');
const {chromium} = require('playwright');

(async () => {
  const [folder, ...names] = process.argv.slice(2);
  const browser = await chromium.launch();
  for (const name of names) {
    const page = await browser.newPage();
    const answer = page.waitForResponse(r => r.url().includes(`/content-pages/${name}`), {timeout: 40000});
    await page.goto(`https://www.gov.il/he/pages/${name}`, {waitUntil: 'commit'});
    fs.writeFileSync(path.join(folder, `${name}.json`), JSON.stringify(await (await answer).json()));
    await page.close();
  }
  await browser.close();
})().catch(error => { console.error(error); process.exit(1); });
