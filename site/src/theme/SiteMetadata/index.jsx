import React from 'react';
import Head from '@docusaurus/Head';
import {useLocation} from '@docusaurus/router';
import useDocusaurusContext from '@docusaurus/useDocusaurusContext';
import {PageMetadata, useThemeConfig} from '@docusaurus/theme-common';

// Replaces the theme's version, which declares every page English (hreflang="en") although
// most of the site is Hebrew. No page here has a translation, so none are declared.
export default function SiteMetadata() {
  const {siteConfig: {url}} = useDocusaurusContext();
  const {image} = useThemeConfig();
  const {pathname} = useLocation();
  const canonical = url + pathname.replace(/(.)\/index$/, '$1/');
  return (
    <>
      <Head>
        <meta name="twitter:card" content="summary_large_image" />
        <meta property="og:site_name" content="Codex Civica" />
        <meta property="og:url" content={canonical} />
        <link rel="canonical" href={canonical} />
        <body />
      </Head>
      <PageMetadata image={image} />
    </>
  );
}
