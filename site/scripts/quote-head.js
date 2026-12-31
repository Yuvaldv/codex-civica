// After the build: puts back the quotes that the minifier takes off the <meta> and <link> tags. Browsers do not need them,
// but programs that draw a preview of a shared link, such as WhatsApp, read these tags with simpler means.
'use strict';

const fs = require('fs');
const path = require('path');

const quoteTag = tag => tag.replace(/"[^"]*"|'[^']*'|=([^\s"'>]+)/g, (part, value) => (value ? `="${value}"` : part));

function quoteHead(html) {
  const end = html.indexOf('</head>');
  return end < 0 ? html : html.slice(0, end).replace(/<(?:html|meta|link)\b(?:"[^"]*"|'[^']*'|[^>"'])*>/g, quoteTag) + html.slice(end);
}

module.exports = {quoteHead};

if (require.main === module) {
  let changed = 0;
  for (const file of fs.readdirSync(path.resolve(__dirname, '../build'), {recursive: true, withFileTypes: true})) {
    if (!file.isFile() || !file.name.endsWith('.html')) continue;
    const at = path.join(file.parentPath, file.name);
    const html = fs.readFileSync(at, 'utf8');
    const quoted = quoteHead(html);
    if (quoted !== html) { fs.writeFileSync(at, quoted); changed++; }
  }
  // Google reads the first 2 MB of a page: a longer one is not to be published before it is made lighter or divided.
  const LIMIT = 1_900_000;
  const heavy = fs.readdirSync(path.resolve(__dirname, '../build'), {recursive: true, withFileTypes: true})
    .filter(file => file.isFile() && file.name.endsWith('.html')).map(file => path.join(file.parentPath, file.name))
    .filter(file => fs.statSync(file).size > LIMIT && !fs.existsSync(file.replace(/\.html$/, '-2.html'))) // scripts/text-pages.js
    .filter(file => !/<meta\b[^>]*name="?robots"?[^>]*noindex/.test(fs.readFileSync(file, 'utf8').split('</head>')[0])); // no search engine reads it
  if (heavy.length) {
    console.error(`Over ${LIMIT} bytes, more than search engines read:\n${heavy.join('\n')}`);
    process.exit(1);
  }
  console.log(`${changed} pages with quoted tags`);
}
