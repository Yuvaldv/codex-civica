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
const {breadcrumbs} = require('./collection-json-ld');
const lawJsonLd = require('./law-json-ld');
const {titlesOf, withSite} = require('./titles');
const COUNTRIES = require('../src/countries');

const ROOT = path.resolve(__dirname, '../..');
// The collections whose pages are written here: those with `mould` in src/countries/<country>.json.
const COLLECTIONS = COUNTRIES.flatMap(country => Object.entries(country.collections)
  .filter(([, collection]) => collection.mould)
  .map(([name, {path: folder, files}]) => ({name, folder, files: files ?? folder, country, ...require(`./countries/${country.key}`)[name]})));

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

const NOT_SEARCHED = / data-pagefind-body(?:="[^"]*")?/;
const RAW = new Set(['html', 'remarks', 'jsonLd', 'crumbs', 'data']); // ready to be put in the page as they are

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
  .replace(/href="\.\.\/\.\.\/((?:laws|regulations|state-[a-z]+)\/[a-z-]+\/[\w-]+)\.md/g, `href="${baseUrl}$1`)
  .replace(/href="\.\/([\w-]+)\.md/g, `href="${baseUrl}${folder}/$1`);

/** Marks the notes on provisions that start on a later day; see future-notes.js. */
const futureNotes = (html, badge) => html.replace(/<small>([\s\S]*?)<\/small>/g, (note, inner) => {
  const from = futureStart(inner.replace(/<[^>]*>/g, '').replace(/&quot;/g, '"'));
  return from ? `<span data-from="${from}">${badge} </span>${note}` : note;
});

/** Headings without a gap: a text that has no parts, and starts its sections at h3, starts them at h2. */
function closeGaps(html) {
  const used = [...new Set([...html.matchAll(/<h([2-6])>/g)].map(([, level]) => Number(level)))].sort();
  return html.replace(/<(\/?)h([2-6])>/g, (_, slash, level) => `<${slash}h${used.indexOf(Number(level)) + 2}>`);
}

// Google reads the first 2 MB of a page. What is after it in a very long text also stands on a page of its own,
// <id>-2, which leads back to the whole. Readers and the search here use the whole text.
const READ = 1_900_000;
const CUT = 1_800_000;

function restOf(page, html, {name, address, words}) {
  if (Buffer.byteLength(page) <= READ) return null;
  const start = CUT - Buffer.byteLength(page.slice(0, page.indexOf(html)));
  const at = Buffer.from(html).subarray(0, start).toString().replace(/\ufffd+$/, '').search(/<h[2-4]>(?![\s\S]*<h[2-4]>)/);
  const rest = html.slice(at);
  if (at < 0 || Buffer.byteLength(rest) > CUT) throw new Error(`text-pages: ${name} does not fit in two pages`);
  const ids = new Set([...rest.matchAll(/ id="([^"]*)"/g)].map(([, id]) => id));
  const note = say(words.rest, {name: `<a href="${address}">${escapeHtml(name)}</a>`});
  return `<h1>${escapeHtml(say(words.restTitle, {name}))}</h1>\n<p>${note}</p>\n${
    rest.replace(/ href="#([^"]*)"/g, (link, id) => (ids.has(id) || ids.has(decodeURIComponent(id)) ? link : ` href="${address}#${id}"`))}`;
}

const say = (text, values) => text.replace(/\{(\w+)\}/g, (_, name) => values[name]);

// ─── The plugin ─────────────────────────────────────────────────────────────

// The pages are written by `node scripts/text-pages.js` (postbuild), when Docusaurus has ended: it holds more
// than 10 GB until then, and both together do not fit in the 16 GB of a build machine.
const HANDOVER = path.resolve(__dirname, '../.docusaurus/text-pages.json');

module.exports = function textPages({siteConfig: {title, url}, baseUrl}) {
  return {
    name: 'text-pages',
    postBuild({outDir}) {
      fs.writeFileSync(HANDOVER, JSON.stringify({siteConfig: {title, url}, baseUrl, outDir}));
    },
  };
};

async function writePages({siteConfig, baseUrl, outDir}) {
  const toHtml = await markdown();
  for (const {name: collection, folder, files, country, describe, editText, takeRemarks, values, sameAs = {}, ...about} of COLLECTIONS) {
    const day = dayIn(country);
    const {lists} = require('./generate-law-index');
    const names = new Map(lists(country).laws.map(({id, name}) => [id, name]));
    const homes = country.ready && !country.noindex ? require('./groups').homesOf(country, collection) : new Map();
    const {indexLabel} = country.collections[collection];
    const texts = idsIn(files).map(id => {
      const {data, content} = matter(fs.readFileSync(path.join(ROOT, files, `${id}.md`), 'utf8'));
      return {id, data, content, law: describe(data, content)};
    });
    const titles = titlesOf(texts.filter(({id, data}) => !data.missing_text && !sameAs[id]).map(text => ({...text, name: text.law.name})), about, new Set(names.values()));
    const mouldFile = path.join(outDir, folder, ':id.html');
    // The minifier takes the quotes off a value without spaces, as a mark is; what comes in its place needs them.
    const {root, pieces} = cut(fs.readFileSync(mouldFile, 'utf8').replace(/=(@@[\w.]+@@)(?=[\s>])/g, '="$1"'));
    fs.unlinkSync(mouldFile);
    for (const {id, data, content: whole, law} of texts) {
      // Remarks at the end of the file that the page shows below the text.
      const {text: content, list, count: remarksCount} = takeRemarks?.(whole) ?? {text: whole};
      const {ended} = law;
      const enabling = (law.enabling ?? []).filter(i => names.has(i)).map(i => ({id: i, name: names.get(i)}));
      const text = siteLinks(toHtml(editText ? editText(content, data) : content), baseUrl, folder);
      const blank = Object.fromEntries(['kind', 'category', 'status', 'notYet', 'temporary'].map(key => [key, null]));
      const missing = Boolean(data.missing_text);
      const title = (about.inTitle ?? (name => name))(titles.get(id) ?? law.name);
      // Texts of one name are told apart in the description too.
      const description = law.description.replace(law.name, () => title);
      const address = `${siteConfig.url}${baseUrl}${folder}/${id}`;
      const legislation = (about.jsonLd ?? lawJsonLd)({law: {...law, description}, frontMatter: data, id, country, url: address});
      const home = homes.get(id) ?? null;
      const own = `${baseUrl}${folder}/`;
      const canonical = sameAs[id] ? `${siteConfig.url}${own}${sameAs[id]}` : null;
      const trail = [{name: siteConfig.title, path: baseUrl}, {name: indexLabel, path: `${baseUrl}${folder}`}, ...(home ? [home] : []), {name: law.name, path: own + id}];
      const pageValues = {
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
        restPath: null,
        html: closeGaps(pieces.notYet ? futureNotes(text, fill(pieces.notYet, {})) : text),
        title: withSite(title, siteConfig.title), home, homeName: home?.name ?? null, homePath: home?.path ?? null,
        data: inScript({id, name: law.name, title, description, jsonLd: legislation, ...(home && {home}), ...(canonical && {canonical})}),
        crumbs: inScript(breadcrumbs(siteConfig.url, trail)),
        description, jsonLd: inScript(legislation),
      };
      let page = canonical ? fill(root, pageValues).replace(/(<link\b[^>]*rel="?canonical"? href=)(?:"[^"]*"|[^\s>]+)/, `$1"${canonical}"`) : fill(root, pageValues);
      const words = require(`../src/words/${country.lang}.json`).longText;
      const rest = !country.noindex && restOf(page, pageValues.html, {name: law.name, address: own + id, words});
      if (rest) {
        const second = `${id}-2`;
        if (fs.existsSync(path.join(ROOT, files, `${second}.md`))) throw new Error(`text-pages: ${second} is a text of its own`);
        const restTitle = say(words.restTitle, {name: title});
        const about = say(words.restDescription, {name: law.name});
        page = fill(root, {...pageValues, restPath: own + second});
        fs.writeFileSync(path.join(outDir, folder, `${second}.html`), fill(root, {
          ...pageValues, id: second, html: rest, title: withSite(restTitle, siteConfig.title), description: about,
          data: inScript({id: second, name: law.name, title: restTitle, description: about, jsonLd: legislation, ...(home && {home})}),
          crumbs: inScript(breadcrumbs(siteConfig.url, [...trail, {name: restTitle, path: own + second}])),
        }).replace(NOT_SEARCHED, ''));
      }
      // A page that only says that the text is missing is kept from search engines and from the search here.
      fs.writeFileSync(path.join(outDir, folder, `${id}.html`), missing
        ? page.replace('</head>', '<meta name="robots" content="noindex"></head>').replace(NOT_SEARCHED, '') : page);
    }
  }
}
module.exports.COLLECTIONS = COLLECTIONS;
module.exports.pagesOf = pagesOf;
module.exports.cut = cut;
module.exports.fill = fill;
module.exports.markdown = markdown;

if (require.main === module) {
  writePages(JSON.parse(fs.readFileSync(HANDOVER, 'utf8'))).catch(error => {
    console.error(error);
    process.exit(1);
  });
}
