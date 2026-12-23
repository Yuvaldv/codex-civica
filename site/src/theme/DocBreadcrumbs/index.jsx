import React from 'react';
import Head from '@docusaurus/Head';
import Link from '@docusaurus/Link';
import {useDoc} from '@docusaurus/plugin-content-docs/client';
import useDocusaurusContext from '@docusaurus/useDocusaurusContext';
import {countryForPath} from '../../countryConfig';

export default function DocBreadcrumbs() {
  const {siteConfig} = useDocusaurusContext();
  const {metadata} = useDoc();
  const country = countryForPath(metadata.permalink);
  if (!country || metadata.id === 'index') return null;

  const root = country.pathPrefix.slice(0, -1);
  const trail = [
    {name: siteConfig.title, path: siteConfig.baseUrl},
    {name: country.indexLabel, path: siteConfig.baseUrl.replace(/\/$/, '') + root},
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
      <Link to="/">{siteConfig.title}</Link> / <Link to={root}>{country.indexLabel}</Link>
    </nav>
  );
}
