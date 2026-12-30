// What search engines are told about the way to a page, and about a page that is a list (schema.org).
'use strict';

/** trail: [{name, path}] from the home page on; url: the address of the site, without a slash at the end. */
const breadcrumbs = (url, trail) => ({
  '@context': 'https://schema.org',
  '@type': 'BreadcrumbList',
  itemListElement: trail.map(({name, path}, i) => ({'@type': 'ListItem', position: i + 1, name, item: url + path})),
});

const collectionPage = ({url, name, description, lang, country}) => ({
  '@context': 'https://schema.org',
  '@type': 'CollectionPage',
  name, description, url,
  inLanguage: lang,
  about: {'@type': 'Country', name: country},
  isAccessibleForFree: true,
  isPartOf: {'@type': 'WebSite', name: 'Codex Civica', url: `${new URL(url).origin}/`},
});

module.exports = {breadcrumbs, collectionPage};
