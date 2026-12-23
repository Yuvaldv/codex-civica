import React from 'react';
import Head from '@docusaurus/Head';
import Link from '@docusaurus/Link';
import {useDoc} from '@docusaurus/plugin-content-docs/client';
import useDocusaurusContext from '@docusaurus/useDocusaurusContext';
import {countryForPath, collectionOf} from '../../countryConfig';

export default function DocBreadcrumbsOfDoc(props) {
  const doc = useDoc();
  return props.metadata || doc.metadata.id !== 'page' ? <Trail metadata={props.metadata ?? doc.metadata} /> : null;
}

function Trail({metadata}) {
  const {siteConfig} = useDocusaurusContext();
  const country = countryForPath(metadata.permalink);
  if (!country || metadata.id === 'index') return null;

  const {pathPrefix, indexLabel} = country[collectionOf(metadata.permalink, country)] ?? country;
  const root = pathPrefix.slice(0, -1);
  const trail = [
    {name: siteConfig.title, path: siteConfig.baseUrl},
    {name: indexLabel, path: siteConfig.baseUrl.replace(/\/$/, '') + root},
    {name: metadata.title, path: metadata.permalink},
  ];
  const jsonLd = {
    '@context': 'https://schema.org',
    '@type': 'BreadcrumbList',
    itemListElement: trail.map(({name, path}, i) => ({
      '@type': 'ListItem', position: i + 1, name, item: siteConfig.url + path,
    })),
  };
  return (
    <nav className="law-breadcrumbs" aria-label="Breadcrumbs">
      <Head><script type="application/ld+json">{JSON.stringify(jsonLd)}</script></Head>
      <Link to="/">{siteConfig.title}</Link> / <Link to={root}>{indexLabel}</Link>
    </nav>
  );
}
