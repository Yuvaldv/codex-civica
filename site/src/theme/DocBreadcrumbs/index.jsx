import React from 'react';
import Head from '@docusaurus/Head';
import Link from '@docusaurus/Link';
import {useDoc} from '@docusaurus/plugin-content-docs/client';
import useDocusaurusContext from '@docusaurus/useDocusaurusContext';
import {breadcrumbs, collectionPage} from '../../../scripts/collection-json-ld';
import {If, mark} from '../../components/mould';
import {placeOf} from '../../countryConfig';

export default function DocBreadcrumbsOfDoc(props) {
  const doc = useDoc();
  return props.metadata || doc.metadata.id !== 'page' ? <Trail metadata={props.metadata ?? doc.metadata} /> : null;
}

function Trail({metadata}) {
  const {siteConfig} = useDocusaurusContext();
  const place = placeOf(metadata.permalink);

  if (!place) return null;

  const {country, collection: {path, indexLabel}} = place;
  const root = `/${path}`;
  const trail = [
    {name: siteConfig.title, path: siteConfig.baseUrl},
    {name: indexLabel, path: siteConfig.baseUrl.replace(/\/$/, '') + root},
  ];
  if (metadata.id === 'index') { // the page of the collection itself: nothing to show above its title
    const {title: name, description} = metadata;
    return (
      <Head>
        <script type="application/ld+json">{JSON.stringify(collectionPage({url: siteConfig.url + trail[1].path, name, description, lang: country.lang, country: country.jsonLdCountryName}))}</script>
        <script type="application/ld+json">{JSON.stringify(breadcrumbs(siteConfig.url, trail))}</script>
      </Head>
    );
  }
  // home: the page of the group that the text belongs to (scripts/groups.js).
  const {home, title, permalink} = metadata;
  const mould = title.startsWith('@@'); // filled by scripts/text-pages.js
  const jsonLd = mould ? mark('crumbs') : JSON.stringify(breadcrumbs(siteConfig.url, [...trail, ...(home ? [home] : []), {name: title, path: permalink}]));
  return (
    <nav className="law-breadcrumbs" aria-label="Breadcrumbs">
      <Head><script type="application/ld+json">{jsonLd}</script></Head>
      <Link to="/">{siteConfig.title}</Link> / <Link to={root}>{indexLabel}</Link>
      {mould ? <If name="home"> / <a href={mark('homePath')}>{mark('homeName')}</a></If> : home && <> / <a href={home.path}>{home.name}</a></>}
    </nav>
  );
}
