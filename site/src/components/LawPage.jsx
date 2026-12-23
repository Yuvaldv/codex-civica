import React from 'react';
import Head from '@docusaurus/Head';
import useDocusaurusContext from '@docusaurus/useDocusaurusContext';
import {countryForPath} from '../countryConfig';
import {EndedBadge, LawBadge, NotYetBadge, useNotYet} from './ForceStatus';
import styles from '../theme/DocItem/Content/styles.module.css';

// Parts shared by the pages Docusaurus builds (theme/DocItem/Content) and those of Bylaw.jsx.

// Marks such as @@published@@ stand for a date in the mould of the bylaw pages.
const isoDate = value => (String(value).startsWith('@@') ? value : value ? new Date(value).toISOString().slice(0, 10) : undefined);

export const hebrewDate = value => new Date(value).toLocaleDateString('he-IL', {timeZone: 'UTC'});

export function LawSeoHead({frontMatter, metadata}) {
  const {siteConfig} = useDocusaurusContext();
  const country = countryForPath(metadata.permalink);
  if (!country) return null;

  const {law, law_id, register_id, title_he, long_title, publication_date, enactment_date, source_url,
    source_revised_at, source_licence} = frontMatter;
  // JSON.stringify leaves out whatever is undefined.
  const jsonLd = law && {
    '@context': 'https://schema.org',
    '@type': 'Legislation',
    name: law.name,
    alternateName: (title_he !== law.name && title_he) || long_title,
    description: law.description,
    legislationIdentifier: String(law_id || register_id || metadata.id),
    legislationType: law.kind,
    legislationDate: isoDate(publication_date || enactment_date),
    legislationJurisdiction: law.authority
      ? {'@type': 'AdministrativeArea', name: law.authority, containedInPlace: {'@type': 'Country', name: country.jsonLdCountryName}}
      : {'@type': 'Country', name: country.jsonLdCountryName},
    legislationLegalForce: law.ended ? 'https://schema.org/NotInForce' : law.notYet
      ? `https://schema.org/${law.notYet.partly ? 'PartiallyInForce' : 'NotInForce'}`
      : law.status === 'תקף' ? 'https://schema.org/InForce' : undefined,
    about: law.category || undefined,
    dateModified: isoDate(source_revised_at),
    isBasedOn: source_url,
    license: source_licence === 'CC BY-SA 4.0'
      ? 'https://creativecommons.org/licenses/by-sa/4.0/'
      : country.key === 'england'
        ? 'https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/'
        : undefined,
    isAccessibleForFree: true,
    inLanguage: country.lang,
    url: siteConfig.url + metadata.permalink,
  };

  return (
    <Head>
      <html lang={country.lang} dir={country.dir} />
      <meta property="og:locale" content={country.locale} />
      <meta property="og:type" content={law ? 'article' : 'website'} />
      {!country.ready && <meta name="robots" content="noindex" />}
      {jsonLd && <script type="application/ld+json">{JSON.stringify(jsonLd)}</script>}
    </Head>
  );
}

export function LawMetaBubbles({frontMatter: {law}, metadata}) {
  const stillAhead = useNotYet(law?.notYet?.from);
  if (!law) return null;

  const isRtl = countryForPath(metadata.permalink)?.dir === 'rtl';
  const tone = {'תקף': styles.active, 'בטל': styles.cancelled, 'פקע': styles.cancelled}[law.status] ?? '';
  return (
    <div className={`${styles.lawMeta} ${isRtl ? styles.lawMetaRtl : ''}`}>
      {[law.kind, law.authority, law.year, law.category, law.ministry].filter(Boolean).map(text => (
        <span key={text} className={styles.bubble}>{text}</span>
      ))}
      {law.ended ? <EndedBadge label={law.ended.label} /> : law.notYet && stillAhead ? <NotYetBadge from={law.notYet.from} /> : law.temporary ? <LawBadge law={law} /> : law.status && <span className={`${styles.bubble} ${tone}`}>{law.status}</span>}
    </div>
  );
}

export function MinistryAttribution({frontMatter}) {
  return (
    <div className={styles.oglAttribution} dir="rtl">
      <p>
        הנוסח מתוך <a href={frontMatter.source_url} target="_blank" rel="noopener noreferrer">{frontMatter.source_name}</a>,
        כפי שנשמר ב<a href="https://www.over.org.il" target="_blank" rel="noopener noreferrer">גרסאות לעם</a>. הטקסט הומר למבנה של Codex Civica.
      </p>
      <p>זהו אינו נוסח רשמי. הנוסח המחייב הוא זה שפורסם ברשומות.</p>
    </div>
  );
}
