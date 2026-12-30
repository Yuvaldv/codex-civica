// Adds the pages of scripts/groups.js to the site.
'use strict';

const COUNTRIES = require('../src/countries');

module.exports = function groupPages() {
  return {
    name: 'group-pages',
    async contentLoaded({actions: {addRoute, createData}}) {
      const {groupsOf} = require('./groups');
      const {lists} = require('./generate-law-index');
      let made = 0;
      for (const country of COUNTRIES.filter(({ready, noindex}) => ready && !noindex)) {
        const laws = new Map(lists(country).laws.map(({id, name}) => [id, name]));
        for (const [name, kinds] of Object.entries(groupsOf(country))) {
          for (const {pages, within, near, about = []} of kinds) {
            for (const page of pages) {
              const [first] = page.entries;
              const texts = page.entries.map(({id, name: text, year, ended, temporary, notYet, ...entry}) => ({
                id, name: text, year, ended, temporary, notYet,
                part: within === 'law' ? entry.enabling?.find(law => laws.has(law)) : within && [entry[within]].flat()[0],
              }));
              const data = {
                country: country.key, collection: name, name: page.name, path: page.path, title: page.title, texts, byLaw: within === 'law',
                laws: within === 'law' ? Object.fromEntries(texts.filter(({part}) => part).map(({part}) => [part, laws.get(part)])) : {},
                about: about.map(key => first[key]).filter(Boolean),
                near: near && {name: first[near], pages: pages.filter(other => other !== page && other.entries[0][near] === first[near])
                  .map(({name: label, path}) => ({name: label, path}))},
              };
              addRoute({
                path: page.path, exact: true, component: '@site/src/components/GroupPage.jsx',
                modules: {group: await createData(`group-${country.key}-${name}-${++made}.json`, JSON.stringify(data))},
              });
            }
          }
        }
      }
    },
  };
};
