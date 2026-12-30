import React from 'react';
import Head from '@docusaurus/Head';
import {useLocation} from '@docusaurus/router';
import useDocusaurusContext from '@docusaurus/useDocusaurusContext';
import {PageMetadata, useThemeConfig} from '@docusaurus/theme-common';
import {countryForPath} from '../../countryConfig';

// Replaces the theme's version, which declares every page English (hreflang="en") although
// most of the site is Hebrew. No page here has a translation, so none are declared.
export default function SiteMetadata() {
  const {siteConfig: {url}} = useDocusaurusContext();
  const {image} = useThemeConfig();
  const {pathname} = useLocation();
  const country = countryForPath(pathname);
  const canonical = url + pathname.replace(/(.)\/index$/, '$1/').replace(/[^\x00-\x7f]+/g, encodeURIComponent);
  return (
    <>
      {/* The page itself says this too, but only once it is loaded: until then a Hebrew text would turn to the left for a
          moment, get another height, and a link to a section in it would end up elsewhere. */}
      {country && <Head><html lang={country.lang} dir={country.dir} /></Head>}
      <Head>
        <meta name="twitter:card" content="summary_large_image" />
        <meta property="og:type" content="website" />
        <meta property="og:site_name" content="Codex Civica" />
        <meta property="og:url" content={canonical} />
        <link rel="canonical" href={canonical} />
        <body />
      </Head>
      <PageMetadata image={image} />
      <Head>
        <meta property="og:image:type" content="image/jpeg" />
        <meta property="og:image:width" content="1200" />
        <meta property="og:image:height" content="630" />
        <meta property="og:image:alt" content="Codex Civica" />
      </Head>
    </>
  );
}
