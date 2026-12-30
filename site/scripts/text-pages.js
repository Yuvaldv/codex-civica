// Writes the pages of the large collections, after Docusaurus has built the site.
//
// Docusaurus compiles each document into a script and an HTML file, which takes more memory than
// there is for thousands of them. Here it builds one page per collection, such as
// /regulations/israel/:id (src/components/TextPage.jsx), and each text gets a copy of it. In that page
//   @@name@@                          stands for a value
//   @@if name@@ … @@end name@@        is kept only when there is such a value
//   @@each name@@ … @@end name@@      is repeated for every item of a list, whose values are @@item.x@@
//   @@piece name@@ … @@end name@@     is taken out, for use inside the text
'use strict';

const fs = require('fs');
const path = require('path');
const matter = require('gray-matter');
const {futureStart} = require('./future-notes');
const lawJsonLd = require('./law-json-ld');
const COUNTRIES = require('../src/countries');

const ROOT = path.resolve(__dirname, '../..');
// The collections whose pages are written here: those with `mould` in src/countries/<country>.json.
const COLLECTIONS = COUNTRIES.flatMap(country => Object.entries(country.collections)
  .filter(([, collection]) => collection.mould)
  .map(([name, {path: folder, files}]) => ({folder, files: files ?? folder, country, ...require(`./countries/${country.key}`)[name]})));

const escapeHtml = text => text.replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#x27;'}[c]));
const inScript = value => JSON.stringify(value).replace(/</g, '\\u003c');
const dayIn = ({locale}) => value => (value ? new Date(value).toLocaleDateString(locale.replace('_', '-'), {timeZone: 'UTC'}) : null);

const idsIn = folder => fs.readdirSync(path.join(ROOT, folder))
  .filter(f => f.endsWith('.md') && f !== 'index.md' && f !== 'page.md').map(f => f.slice(0, -3));

/** The addresses that a built route such as …/regulations/israel/:id stands for; null for other routes. */
function pagesOf(url) {
  const collection = COLLECTIONS.find(c => url.endsWith(`/${c.folder}/:id`));
  return collection ? idsIn(collection.files).map(id => url.replace(':id', id)) : null;
}

// ─── The page ───────────────────────────────────────────────────────────────

const MARK = /@@(?:(if|each|piece|end) )?([\w.]+)@@|:id\b/;

/** The page as a tree of texts, values and blocks, with the pieces taken out. */
function cut(html) {
  const pieces = {};
  const root = [];
  const open = [{nodes: root}];
  for (const part of html.split(/(<script\b[\s\S]*?<\/script>)/)) {
    const script = part.startsWith('<script');
    let rest = part;
    for (let m; (m = rest.match(MARK)); rest = rest.slice(m.index + m[0].length)) {
      const {nodes} = open.at(-1);
      nodes.push(rest.slice(0, m.index));
      const [mark, what, name] = m;
      if (mark === ':id') nodes.push({value: 'id', script});
      else if (!what) nodes.push({value: name, script});
      else if (what === 'end') {
        const block = open.pop();
        if (block.name !== name) throw new Error(`text-pages: @@end ${name}@@ closes ${block.name}`);
      } else {
        const block = {what, name, nodes: []};
        if (what === 'piece') pieces[name] = block.nodes;
        else nodes.push(block);
        open.push(block);
      }
    }
    open.at(-1).nodes.push(rest);
  }
  if (open.length > 1) throw new Error(`text-pages: ${open.at(-1).name} is never closed`);
  return {root, pieces};
}

const RAW = new Set(['html', 'remarks', 'jsonLd', 'data']); // ready to be put in the page as they are

function fill(nodes, values) {
  return nodes.map(node => {
    if (typeof node === 'string') return node;
    if (node.value) {
      const value = node.value.split('.').reduce((v, key) => v?.[key], values);
      if (value === undefined) throw new Error(`text-pages: no value for @@${node.value}@@`);
      if (RAW.has(node.value)) return value;
      const text = String(value ?? '');
      return node.script ? inScript(text).slice(1, -1) : escapeHtml(text);
    }
    const value = values[node.name];
    if (node.what === 'if') return value ? fill(node.nodes, values) : '';
    return value.map(item => fill(node.nodes, {...values, item})).join('');
  }).join('');
}

// ─── The text ───────────────────────────────────────────────────────────────

/** Markdown as the pipelines write it -> HTML. */
async function markdown() {
  const {micromark} = await import('micromark');
  const {gfmTable, gfmTableHtml} = await import('micromark-extension-gfm-table');
  const options = {allowDangerousHtml: true, extensions: [gfmTable()], htmlExtensions: [gfmTableHtml()]};
  return text => micromark(
    // A line that starts with <table> is copied as it is, Markdown and all; after a mark it is read.
    text.replace(/<span id="([^"]*)" \/>/g, '<span id="$1"></span>').replace(/^( *(?:- )?)(?=<table>)/gm, '$1@@table@@'),
    options,
  ).replace(/<p>@@table@@([\s\S]*?)<\/p>/g, '$1').replace(/@@table@@/g, '')
    .replace(/colSpan=/g, 'colspan=').replace(/rowSpan=/g, 'rowspan=');
}

/** Links between the files of the repository -> links between the pages of the site. */
const siteLinks = (html, baseUrl, folder) => html
  .replace(/href="\.\.\/\.\.\/((?:laws|regulations)\/[a-z-]+\/[\w-]+)\.md/g, `href="${baseUrl}$1`)
  .replace(/href="\.\/([\w-]+)\.md/g, `href="${baseUrl}${folder}/$1`);

/** Marks the notes on provisions that start on a later day; see future-notes.js. */
const futureNotes = (html, badge) => html.replace(/<small>([\s\S]*?)<\/small>/g, (note, inner) => {
  const from = futureStart(inner.replace(/<[^>]*>/g, '').replace(/&quot;/g, '"'));
  return from ? `<span data-from="${from}">${badge} </span>${note}` : note;
});

// ─── The plugin ─────────────────────────────────────────────────────────────

module.exports = function textPages({siteConfig, baseUrl}) {
  return {
    name: 'text-pages',
    async postBuild({outDir}) {
      const toHtml = await markdown();
      for (const {folder, files, country, describe, editText, takeRemarks, values} of COLLECTIONS) {
        const day = dayIn(country);
        const {lists} = require('./generate-law-index');
        const names = new Map(lists(country).laws.map(({id, name}) => [id, name]));
        const mouldFile = path.join(outDir, folder, ':id.html');
        // The minifier takes the quotes off a value without spaces, as a mark is; what comes in its place needs them.
        const {root, pieces} = cut(fs.readFileSync(mouldFile, 'utf8').replace(/=(@@[\w.]+@@)(?=[\s>])/g, '="$1"'));
        fs.unlinkSync(mouldFile);
        for (const id of idsIn(files)) {
          const {data, content: whole} = matter(fs.readFileSync(path.join(ROOT, files, `${id}.md`), 'utf8'));
          // Remarks at the end of the file that the page shows below the text.
          const {text: content, list, count: remarksCount} = takeRemarks?.(whole) ?? {text: whole};
          const law = describe(data, content);
          const {ended} = law;
          const enabling = (law.enabling ?? []).filter(i => names.has(i)).map(i => ({id: i, name: names.get(i)}));
          const text = siteLinks(toHtml(editText ? editText(content, data) : content), baseUrl, folder);
          const blank = Object.fromEntries(['kind', 'category', 'status', 'notYet', 'temporary'].map(key => [key, null]));
          const missing = Boolean(data.missing_text);
          const page = fill(root, {
            ...blank, ...law, missing, found: !missing, id, enabling, enabled: enabling.length > 0,
            endedLabel: ended?.label, endedOn: ended?.on, endedDay: day(ended?.on),
            endedNote: ended?.note ?? '', unchecked: !ended,
            repealed: ended?.kind === 'repealed', lapsed: ended?.kind === 'expired' && !ended.on,
            startsOn: day(law.notYet?.from), partly: law.notYet?.partly,
            temporaryOnly: law.temporary && !ended,
            sourceUrl: data.source_url, sourceName: data.source_name, revision: data.source_revision ?? null,
            licence: data.source_licence ?? null, licenceUrl: country.licenceUrl ?? null,
            updatedOn: day(data.source_revised_at),
            consolidated: data.text_version === 'consolidated',
            ...values?.(data, id, content),
            remarks: list ? siteLinks(toHtml(list), baseUrl, folder) : null, remarksCount,
            html: pieces.notYet ? futureNotes(text, fill(pieces.notYet, {})) : text,
            data: inScript({id, name: law.name, description: law.description}),
            jsonLd: inScript(lawJsonLd({law, frontMatter: data, id, country, url: `${siteConfig.url}${baseUrl}${folder}/${id}`})),
          });
          // A page that only says that the text is missing is kept from search engines and from the search here.
          fs.writeFileSync(path.join(outDir, folder, `${id}.html`), missing
            ? page.replace('</head>', '<meta name="robots" content="noindex"></head>').replace(/ data-pagefind-body(?:="[^"]*")?/, '') : page);
        }
      }
    },
  };
};
module.exports.COLLECTIONS = COLLECTIONS;
module.exports.pagesOf = pagesOf;
module.exports.cut = cut;
module.exports.fill = fill;
module.exports.markdown = markdown;
