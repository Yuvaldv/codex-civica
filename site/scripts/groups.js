// The groups of a collection that have a page of their own, such as all the bylaws of one town: /municipal/israel/authority/<town>.
// The lists on the page of the collection are drawn by a script in the browser; these pages are ordinary links, for readers and
// search engines. A collection asks for them with `groups` in src/countries/<country>.json:
//   by      the field that makes the groups; slug is its place in the address
//   min     how many texts make a group worth a page; texts in none of the pages come together on the last one, `rest`
//   within  the field that divides the page
//   near    a field whose equals are linked at the foot, such as the other towns of the district
'use strict';

const {lists} = require('./generate-law-index');

const slugOf = name => name.replace(/["'׳״.,()]/g, '').trim().replace(/[\s/–-]+/g, '-');

const made = {};
/** {collection: [{by, title, pages: [{name, path, title, entries}]}]} */
function groupsOf(country) {
  if (made[country.key]) return made[country.key];
  const all = {};
  for (const [name, collection] of Object.entries(country.collections)) {
    if (!collection.groups) continue;
    const {path: folder, groups: {each, rest}} = collection;
    const entries = lists(country)[name].filter(({missing}) => !missing);
    const compare = (a, b) => a.localeCompare(b, country.lang);
    const kinds = each.map(({by, slug, min, title, ...kind}) => {
      const found = new Map();
      for (const entry of entries) {
        for (const value of [entry[by] ?? []].flat()) found.set(value, [...(found.get(value) ?? []), entry]);
      }
      const pages = [...found].filter(([, {length}]) => length >= min).sort(([a], [b]) => compare(a, b))
        .map(([value, texts]) => ({name: value, path: `/${folder}/${slug}/${slugOf(value)}`, title: title.replace('{group}', value), entries: texts}));
      return {by, ...kind, pages};
    });
    const placed = new Set(kinds.flatMap(({pages}) => pages.flatMap(page => page.entries)));
    const left = entries.filter(entry => !placed.has(entry));
    if (left.length) {
      if (!rest) throw new Error(`groups: ${left.length} texts of ${folder} are in no group`);
      kinds.push({by: 'rest', label: null, pages: [{name: rest.title, path: `/${folder}/${rest.slug}`, title: rest.title, entries: left}]});
    }
    const paths = kinds.flatMap(({pages}) => pages.map(page => page.path));
    const twice = paths.find((path, i) => paths.indexOf(path) !== i);
    if (twice) throw new Error(`groups: two groups at ${twice}`);
    all[name] = kinds;
  }
  return (made[country.key] = all);
}

/** Which group each text belongs to, for the way back from it: id -> {name, path}. The first kind of group wins. */
function homesOf(country, name) {
  const homes = new Map();
  for (const {by, pages} of groupsOf(country)[name] ?? []) {
    const paths = new Map(pages.map(page => [page.name, page.path]));
    // A page that says that its text is missing is on none of the lists, and still leads to the group.
    for (const {id, [by]: values} of lists(country)[name]) {
      const group = by === 'rest' ? pages[0].name : [values ?? []].flat().find(value => paths.has(value));
      if (group && !homes.has(id)) homes.set(id, {name: group, path: encodeURI(paths.get(group))});
    }
  }
  return homes;
}

module.exports = {groupsOf, homesOf};
