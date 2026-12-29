// The redirects of the old short addresses are built as laws/2000714/index.html. The server (CloudFront, see
// infra/aws) answers /laws/2000714 with laws/2000714.html, as for every other page, so each gets a file of that name.
const fs = require('fs');
const path = require('path');

const BUILD = path.resolve(__dirname, '../build');
let made = 0;
(function visit(folder) {
  for (const entry of fs.readdirSync(folder, {withFileTypes: true})) {
    if (!entry.isDirectory()) continue;
    const inside = path.join(folder, entry.name);
    const index = path.join(inside, 'index.html');
    if (fs.existsSync(index) && !fs.existsSync(`${inside}.html`)) {
      fs.copyFileSync(index, `${inside}.html`);
      made++;
    }
    visit(inside);
  }
})(BUILD);
console.log(`${made} short addresses`);
