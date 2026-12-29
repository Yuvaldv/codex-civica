import React from 'react';
import Head from '@docusaurus/Head';
import useDocusaurusContext from '@docusaurus/useDocusaurusContext';
import lawJsonLd from '../../scripts/law-json-ld';
import {countryForPath, useCountry} from '../countryConfig';
import {EndedBadge, LawBadge, MissingBadge, NotYetBadge, useNotYet} from './ForceStatus';
import styles from '../theme/DocItem/Content/styles.module.css';

// Parts shared by the pages Docusaurus builds (theme/DocItem/Content) and those of TextPage.jsx.

export function LawSeoHead({frontMatter, metadata}) {
  const {siteConfig} = useDocusaurusContext();
  const country = countryForPath(metadata.permalink);
  if (!country) return null;

  const {law} = frontMatter;
  const jsonLd = law && lawJsonLd({law, frontMatter, country, id: metadata.id, url: siteConfig.url + metadata.permalink});

  return (
    <Head>
      <html lang={country.lang} dir={country.dir} />
      <meta property="og:locale" content={country.locale} />
      <meta property="og:type" content={law ? 'article' : 'website'} />
      {(!country.ready || country.noindex || frontMatter.missing_text) && <meta name="robots" content="noindex" />}
      {jsonLd && <script type="application/ld+json">{JSON.stringify(jsonLd)}</script>}
    </Head>
  );
}

export const Bubble = ({children}) => <span className={styles.bubble}>{children}</span>;
export const Bubbles = ({children}) => {
  const rtl = useCountry()?.dir === 'rtl';
  return <div className={`${styles.lawMeta} ${rtl ? styles.lawMetaRtl : ''}`}>{children}</div>;
};

/** children: labels that only this country has. */
export function LawMetaBubbles({law, missing, children}) {
  const stillAhead = useNotYet(law?.notYet?.from);
  if (!law) return null;

  const tone = {in: styles.active, out: styles.cancelled}[law.force] ?? '';
  return (
    <Bubbles>
      {[law.kind, law.authority, law.year, law.category, law.ministry].filter(Boolean).map(text => <Bubble key={text}>{text}</Bubble>)}
      {law.ended ? <EndedBadge label={law.ended.label} /> : law.notYet && stillAhead ? <NotYetBadge from={law.notYet.from} /> : law.temporary ? <LawBadge law={law} /> : law.status && <span className={`${styles.bubble} ${tone}`}>{law.status}</span>}
      {missing && <MissingBadge />}
      {children}
    </Bubbles>
  );
}
