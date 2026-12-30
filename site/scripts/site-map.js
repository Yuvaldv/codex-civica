// The map of the site: /site-map, and under it plain lists of the texts of each published country. The lists of the
// large collections are drawn by a script in the browser, so these are the ordinary links that lead to every text.
'use strict';

const COUNTRIES = require('../src/countries');

const PER_PAGE = 500;

module.exports = function siteMap() {
  return {
    name: 'site-map',
    async contentLoaded({actions: {addRoute, createData}}) {
      const {lists} = require('./generate-law-index');
      const all = [];
      for (const country of COUNTRIES.filter(({ready, noindex}) => ready && !noindex)) {
        const collections = [];
        for (const [name, entries] of Object.entries(lists(country))) {
          const compare = (a, b) => (a ?? '').localeCompare(b ?? '', country.lang);
          const texts = entries.filter(({missing}) => !missing) // a page that only says that the text is missing
            .map(({id, name, authority}) => ({id, name, ...(authority && {group: authority})}))
            .sort((a, b) => compare(a.group, b.group) || compare(a.name, b.name));
          const folder = country.collections[name].path;
          const pages = Math.ceil(texts.length / PER_PAGE);
          for (let page = 1; page <= pages; page++) {
            const data = {country: country.key, name, folder, page, pages, texts: texts.slice((page - 1) * PER_PAGE, page * PER_PAGE)};
            addRoute({
              path: `/site-map/${folder}/${page}`, exact: true, component: '@site/src/components/SiteMapList.jsx',
              modules: {list: await createData(`site-map-${country.key}-${name}-${page}.json`, JSON.stringify(data))},
            });
          }
          collections.push({name, count: texts.length, pages});
        }
        all.push({country: country.key, collections});
      }
      addRoute({
        path: '/site-map', exact: true, component: '@site/src/components/SiteMap.jsx',
        modules: {countries: await createData('site-map.json', JSON.stringify(all))},
      });
    },
  };
};
