import React from 'react';
import Head from '@docusaurus/Head';
import Content from '@theme-original/DocItem/Content';
import {useDoc} from '@docusaurus/plugin-content-docs/client';
import useDocusaurusContext from '@docusaurus/useDocusaurusContext';
import {GENERATED_LAW_META} from '../../../generatedLawMeta';
import {countryForPath} from '../../../countryConfig';
import styles from './styles.module.css';

// Sourced verbatim from https://www.legislation.gov.uk/contributors — additional
// attribution legislation.gov.uk requires on top of the standard OGL v3 notice,
// for content contributed by a named third party rather than Crown-authored directly.
// None of the current England batch triggers these (dc:publisher is uniformly
// "Statute Law Database"), but the branch is real and sourced, not speculative.
const PUBLISHER_ATTRIBUTIONS = {
  'Westlaw UK': 'Westlaw UK derived from Crown Copyright material and contributed to legislation.gov.uk.',
  'British History Online': 'British History Online derived from Crown Copyright material and contributed to legislation.gov.uk.',
};

function LawSeoHead() {
  const {siteConfig} = useDocusaurusContext();
  const {frontMatter, metadata} = useDoc();
  const country = countryForPath(metadata.permalink);
  if (!country) return null;

  const url = siteConfig.url + metadata.permalink;
  let jsonLd;

  if (country.key === 'israel') {
    const {bill_id, law_id, publication_date, law_validity, title_he} = frontMatter;
    const id = String(bill_id || law_id || '');
    jsonLd = {
      '@context': 'https://schema.org',
      '@type': 'Legislation',
      name: title_he || metadata.title,
      ...(id && {legislationIdentifier: id}),
      ...(publication_date && {legislationDate: publication_date}),
      legislationJurisdiction: {'@type': 'Country', name: country.jsonLdCountryName},
      legislationStatus: law_validity === 'תקף' ? 'InForce' : law_validity || undefined,
      inLanguage: country.lang,
      url,
    };
  } else {
    const {enactment_date} = frontMatter;
    jsonLd = {
      '@context': 'https://schema.org',
      '@type': 'Legislation',
      name: metadata.title,
      legislationIdentifier: metadata.id,
      ...(enactment_date && {legislationDate: enactment_date}),
      legislationJurisdiction: {'@type': 'Country', name: country.jsonLdCountryName},
      inLanguage: country.lang,
      url,
    };
  }

  return (
    <Head>
      <html lang={country.lang} dir={country.dir} />
      <meta property="og:locale" content={country.locale} />
      <script type="application/ld+json">{JSON.stringify(jsonLd)}</script>
    </Head>
  );
}

function LawMetaBubbles() {
  const {frontMatter, metadata} = useDoc();
  const country = countryForPath(metadata.permalink);
  if (country?.key !== 'israel') return null;

  const {bill_id, law_id, publication_date} = frontMatter;
  const id = String(bill_id || law_id || '');
  if (!id) return null;

  const meta = GENERATED_LAW_META[id] || {};
  const year = publication_date ? new Date(publication_date).getFullYear() : meta.year || null;
  const categoryHe = meta.categoryLabelHe || null;
  const ministerHe = meta.ministerHe || null;
  const statusHe = meta.statusHe || 'תקף';
  const isActive = statusHe === 'תקף';

  return (
    <div className={`${styles.lawMeta} ${styles.lawMetaRtl}`}>
      {year && <span className={styles.bubble}>{year}</span>}
      {categoryHe && <span className={styles.bubble}>{categoryHe}</span>}
      {ministerHe && <span className={styles.bubble}>{ministerHe}</span>}
      <span className={`${styles.bubble} ${isActive ? styles.active : styles.cancelled}`}>
        {statusHe}
      </span>
    </div>
  );
}

// Israeli pages converted from the Knesset PDF of the original enacting bill carry
// the text as first enacted, NOT the law as it stands today. Say so on every such
// page until it is replaced by a consolidated text (text_version: consolidated).
function OriginalTextWarning() {
  const {frontMatter, metadata} = useDoc();
  const country = countryForPath(metadata.permalink);
  if (country?.key !== 'israel' || !frontMatter.law_id) return null;
  if (frontMatter.text_version === 'consolidated') return null;

  const year = value => (value ? new Date(value).getFullYear() : null);
  const enacted = year(frontMatter.publication_date);
  const latest = year(frontMatter.latest_publication_date);

  return (
    <div className={styles.originalTextWarning} role="note" dir="rtl">
      <strong>שימו לב: זהו הנוסח המקורי{enacted ? ` משנת ${enacted}` : ''}, ולא הנוסח המעודכן.</strong>{' '}
      תיקונים שנעשו בחוק מאז חקיקתו אינם כלולים בדף זה
      {latest && latest !== enacted ? ` (הפרסום האחרון הנוגע לחוק הוא משנת ${latest})` : ''}.
      {' '}אין להסתמך עליו כעל הדין הקיים.
    </div>
  );
}

// Consolidated Israeli pages: credit the source (CC BY-SA requires it) and name any
// amendment the Knesset register lists but the source text does not mention yet.
function PendingAmendments() {
  const {frontMatter} = useDoc();
  const pending = frontMatter.pending_amendments;
  if (!pending?.length) return null;

  return (
    <div className={styles.originalTextWarning} role="note" dir="rtl">
      <strong>ייתכן שהנוסח אינו כולל את התיקונים האחרונים.</strong>{' '}
      במרשם הכנסת מופיעים פרסומים שלא זוהו בנוסח זה:
      <ul>{pending.map(name => <li key={name}>{name}</li>)}</ul>
    </div>
  );
}

function ConsolidatedAttribution() {
  const {frontMatter} = useDoc();
  if (frontMatter.text_version !== 'consolidated') return null;

  const {source_name, source_url, source_revision, source_revised_at, source_licence} = frontMatter;
  const revised = new Date(source_revised_at).toLocaleDateString('he-IL', {timeZone: 'UTC'});
  return (
    <div className={styles.oglAttribution} dir="rtl">
      <p>
        נוסח משולב מתוך <a href={source_url} target="_blank" rel="noopener noreferrer">{source_name}</a>{' '}
        (גרסה {source_revision}, {revised}), ברישיון{' '}
        <a
          href="https://creativecommons.org/licenses/by-sa/4.0/deed.he"
          target="_blank"
          rel="license noopener noreferrer">
          {source_licence}
        </a>
        . הטקסט הומר למבנה של Codex Civica, והדף מופץ באותו רישיון.
      </p>
      <p>זהו אינו נוסח רשמי. הנוסח המחייב הוא זה שפורסם ברשומות.</p>
    </div>
  );
}

function EnglandMetaBubbles() {
  const {metadata} = useDoc();
  const country = countryForPath(metadata.permalink);
  if (country?.key !== 'england') return null;

  const meta = GENERATED_LAW_META[metadata.id] || {};
  if (!meta.year && !meta.status) return null;

  return (
    <div className={styles.lawMeta}>
      {meta.year && <span className={styles.bubble}>{meta.year}</span>}
      {meta.status && <span className={styles.bubble}>{meta.status}</span>}
    </div>
  );
}

function OglAttribution() {
  const {frontMatter, metadata} = useDoc();
  const country = countryForPath(metadata.permalink);
  if (country?.key !== 'england') return null;

  const extra = frontMatter.publisher && PUBLISHER_ATTRIBUTIONS[frontMatter.publisher];

  return (
    <div className={styles.oglAttribution}>
      <p>
        Contains public sector information from{' '}
        <a href="https://www.legislation.gov.uk/" target="_blank" rel="noopener noreferrer">
          legislation.gov.uk
        </a>
        , licensed under the{' '}
        <a
          href="https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/"
          target="_blank"
          rel="noopener noreferrer">
          Open Government Licence v3.0
        </a>
        .
      </p>
      {extra && <p>{extra}</p>}
    </div>
  );
}

export default function DocItemContentWrapper(props) {
  const {frontMatter} = useDoc();
  return (
    <>
      <LawSeoHead />
      <LawMetaBubbles />
      <OriginalTextWarning />
      <PendingAmendments />
      <EnglandMetaBubbles />
      {frontMatter.text_version === 'consolidated' ? (
        <div className="law-consolidated">
          <Content {...props} />
        </div>
      ) : (
        <Content {...props} />
      )}
      <OglAttribution />
      <ConsolidatedAttribution />
    </>
  );
}
