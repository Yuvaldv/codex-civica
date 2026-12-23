// Writes the page of every municipal bylaw, after Docusaurus has built the site.
//
// Docusaurus compiles each document into a script and an HTML file, which takes more memory than
// there is for thousands of them. Here it builds one page, /municipal/israel/:id
// (src/components/Bylaw.jsx), and each bylaw gets a copy of it with its own text.
'use strict';

const fs = require('fs');
const path = require('path');
const matter = require('gray-matter');
const {describeBylaw} = require('./law-meta');

const SOURCE = path.resolve(__dirname, '../../municipal/israel');
const ROUTE = 'municipal/israel/:id';

const escapeHtml = text => text.replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#x27;'}[c]));
const inScript = value => JSON.stringify(value).replace(/</g, '\\u003c');
const day = value => (value ? new Date(value).toISOString().slice(0, 10) : '');

const bylawIds = () => fs.readdirSync(SOURCE).filter(f => /^\d+\.md$/.test(f)).map(f => f.slice(0, -3));

// `mould` has marks such as @@name@@; the pieces between them never change.
function fill(pieces, id, law, html) {
  return pieces.map(({text, mark, script}) => {
    if (!mark) return text;
    if (mark === 'id') return id;
    if (mark === 'html') return html;
    if (mark === 'data') return inScript(law);
    const value = String(law[mark] ?? '');
    return script ? inScript(value).slice(1, -1) : escapeHtml(value);
  }).join('').replace(/"legislationDate":"",?/, ''); // some bylaws do not say when they were published
}

function cut(mould) {
  const pieces = [];
  for (const part of mould.split(/(<script\b[\s\S]*?<\/script>)/)) {
    const script = part.startsWith('<script');
    for (const text of part.split(/("@@data@@"|@@\w+@@|:id\b)/)) {
      const mark = text === ':id' ? 'id' : text.match(/^"?@@(\w+)@@"?$/)?.[1];
      pieces.push({text, mark, script});
    }
  }
  return pieces;
}

module.exports = function bylawPages() {
  return {
    name: 'bylaw-pages',
    async postBuild({outDir}) {
      const {micromark} = await import('micromark');
      const {gfmTable, gfmTableHtml} = await import('micromark-extension-gfm-table');
      const file = path.join(outDir, `${ROUTE}.html`);
      const pieces = cut(fs.readFileSync(file, 'utf8'));
      const marks = new Set(pieces.map(p => p.mark).filter(Boolean));
      for (const mark of ['id', 'name', 'description', 'html', 'data']) {
        if (!marks.has(mark)) throw new Error(`bylaw-pages: @@${mark}@@ is missing from the page mould`);
      }
      fs.unlinkSync(file);
      for (const id of bylawIds()) {
        const {data, content} = matter(fs.readFileSync(path.join(SOURCE, `${id}.md`), 'utf8'));
        const {name, authority, authorityType, district, category, year, temporary, description} = describeBylaw(data);
        const law = {
          name, authority, authorityType, district, category, year, temporary, description,
          sourceUrl: data.source_url, sourceName: data.source_name, published: day(data.publication_date),
          updated: day(data.source_revised_at),
          updatedOn: new Date(data.source_revised_at).toLocaleDateString('he-IL', {timeZone: 'UTC'}),
        };
        const html = micromark(content.replace(/<span id="([^"]*)" \/>/g, '<span id="$1"></span>'), {
          allowDangerousHtml: true, extensions: [gfmTable()], htmlExtensions: [gfmTableHtml()],
        });
        fs.writeFileSync(path.join(outDir, 'municipal/israel', `${id}.html`), fill(pieces, id, law, html));
      }
    },
  };
};
module.exports.bylawIds = bylawIds;
module.exports.MOULD_ROUTE = ROUTE;
