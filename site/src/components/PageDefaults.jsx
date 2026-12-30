import React from 'react';
import Head from '@docusaurus/Head';
import useDocusaurusContext from '@docusaurus/useDocusaurusContext';
import useBaseUrl from '@docusaurus/useBaseUrl';
import {useLocation} from '@docusaurus/router';
import {countryForPath} from '../countryConfig';

/**
 * Stands in for SiteMetadataDefaults of Docusaurus (see pageDefaults in docusaurus.config.ts), which calls every page English.
 * What it says is applied in the browser before the page itself is there, so a Hebrew text was turned to the left and back:
 * it jumped, and a long law was laid out twice.
 */
export default function PageDefaults() {
  const {siteConfig: {favicon, title}} = useDocusaurusContext();
  const {pathname} = useLocation();
  const {lang, dir} = countryForPath(pathname) ?? {lang: 'en', dir: 'ltr'};
  return (
    <Head>
      <html lang={lang} dir={dir} />
      <title>{title}</title>
      <meta property="og:title" content={title} />
      <meta name="viewport" content="width=device-width, initial-scale=1.0" />
      <link rel="icon" href={useBaseUrl(favicon)} />
    </Head>
  );
}
