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
const {describeBylaw, describeExtensionOrder, describeRegulation, describeTreaty} = require('./law-meta');
const {futureStart} = require('./future-notes');
const lawJsonLd = require('./law-json-ld');
const COUNTRIES = require('../src/countries.json');

const ROOT = path.resolve(__dirname, '../..');
const COLLECTIONS = [
  {folder: 'regulations/israel', country: 'israel', describe: describeRegulation},
  {folder: 'municipal/israel', country: 'israel', describe: describeBylaw},
  {folder: 'extension-orders/israel', country: 'israel', describe: describeExtensionOrder},
  {folder: 'treaties/israel', country: 'israel', describe: describeTreaty},
];

const escapeHtml = text => text.replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#x27;'}[c]));
const inScript = value => JSON.stringify(value).replace(/</g, '\\u003c');
const hebrewDay = value => new Date(value).toLocaleDateString('he-IL', {timeZone: 'UTC'});

const idsIn = folder => fs.readdirSync(path.join(ROOT, folder))
  .filter(f => f.endsWith('.md') && f !== 'index.md' && f !== 'page.md').map(f => f.slice(0, -3));

/** The addresses that a built route such as …/regulations/israel/:id stands for; null for other routes. */
function pagesOf(url) {
  const collection = COLLECTIONS.find(c => url.endsWith(`/${c.folder}/:id`));
  return collection ? idsIn(collection.folder).map(id => url.replace(':id', id)) : null;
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

const RAW = new Set(['html', 'jsonLd', 'data']); // ready to be put in the page as they are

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
  .replace(/href="\.\.\/\.\.\/((?:laws|regulations)\/israel\/\d+)\.md/g, `href="${baseUrl}$1`)
  .replace(/href="\.\/(\d+)\.md/g, `href="${baseUrl}${folder}/$1`);

// The search of the official gazette. It also finds numbers that contain the one asked for, so 29 finds
// 12529 as well; the years around the publication leave only the right booklet.
const GAZETTE = 'https://www.gov.il/he/departments/dynamiccollectors/gazette-official?skip=0';
function gazetteUrl({gazette_booklet: booklet, publication_date: published}) {
  if (!booklet) return GAZETTE;
  const year = new Date(published).getUTCFullYear();
  return `${GAZETTE}&FolderType=3&BookletNum=${booklet}&PublishDate_from=${year - 1}-01-01&PublishDate_to=${year + 1}-12-31`;
}

const OMITTED = /\((?:הטופס|הטפסים|התרשים|התרשימים|המפה|המפות)(?: הושמט[הו]?)\)/;
const FORM = /^\s*- טופס (?:מס' ?)?[\dא-ת][^\s:.]{0,8}(?:\s*[:.]|\s+[-–]|\s*<|\s*$)/;

/** Adds a link to the booklet after each form that the source names and leaves out. */
function linkForms(markdown, data) {
  if (!data.gazette_booklet) return markdown;
  const link = ` <small class="site-note" data-pagefind-ignore>[לחוברת המקורית ברשומות](${gazetteUrl(data)})</small>`;
  const lines = markdown.split('\n');
  const next = i => lines.slice(i + 1).find(line => line.trim()) ?? '';
  return lines.map((line, i) => {
    const bare = FORM.test(line) && !/בוטל|נמחק/.test(line) && (/^(?:---|## |$)/.test(next(i)) || FORM.test(next(i)));
    return bare || OMITTED.test(line) ? line + link : line;
  }).join('\n');
}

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
      const names = new Map(JSON.parse(fs.readFileSync(path.resolve(__dirname, '../src/generated/lawIndex.json'), 'utf8'))
        .map(({id, name}) => [id, name]));
      for (const {folder, country, describe} of COLLECTIONS) {
        const mouldFile = path.join(outDir, folder, ':id.html');
        const {root, pieces} = cut(fs.readFileSync(mouldFile, 'utf8'));
        fs.unlinkSync(mouldFile);
        for (const id of idsIn(folder)) {
          const {data, content} = matter(fs.readFileSync(path.join(ROOT, folder, `${id}.md`), 'utf8'));
          const law = describe(data, content);
          const enabling = (law.enabling ?? []).filter(i => names.has(i)).map(i => ({id: i, name: names.get(i)}));
          const text = siteLinks(toHtml(linkForms(content, data)), baseUrl, folder);
          fs.writeFileSync(path.join(outDir, folder, `${id}.html`), fill(root, {
            ...law, id, enabling, enabled: enabling.length > 0,
            endedLabel: law.ended?.label, endedOn: law.ended?.on, repealed: law.ended?.label === 'בוטל',
            lapsed: law.ended?.label === 'פקע' && !law.ended.on,
            endedDay: law.ended?.on ? hebrewDay(law.ended.on) : null,
            authorityQuery: encodeURIComponent(law.authority ?? ''),
            temporaryOnly: law.temporary && !law.ended,
            sourceUrl: data.source_url, sourceName: data.source_name, revision: data.source_revision ?? null,
            updatedOn: data.source_revised_at ? hebrewDay(data.source_revised_at) : null,
            consolidated: data.text_version === 'consolidated', warning: data.warning ?? null, warningNote: data.warning_note ?? null,
            booklet: data.gazette_booklet ?? null, gazetteUrl: gazetteUrl(data),
            html: pieces.notYet ? futureNotes(text, fill(pieces.notYet, {})) : text,
            data: inScript({id, name: law.name, description: law.description}),
            jsonLd: inScript(lawJsonLd({
              law, frontMatter: data, id, country: COUNTRIES.find(c => c.key === country),
              url: `${siteConfig.url}${baseUrl}${folder}/${id}`,
            })),
          }));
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
module.exports.linkForms = linkForms;
