import React from 'react';
import Head from '@docusaurus/Head';
import Content from '@theme-original/DocItem/Content';
import {useDoc} from '@docusaurus/plugin-content-docs/client';
import useDocusaurusContext from '@docusaurus/useDocusaurusContext';
import {countryForPath} from '../../../countryConfig';
import {EndedBadge, EndedNotice, LawBadge, NotYetBadge, NotYetNotice, useNotYet} from '../../../components/ForceStatus';
import {EnabledBy, RegulationsOfLaw} from '../../../components/Regulations';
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

const isoDate = value => (value ? new Date(value).toISOString().slice(0, 10) : undefined);

function LawSeoHead() {
  const {siteConfig} = useDocusaurusContext();
  const {frontMatter, metadata} = useDoc();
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
    legislationJurisdiction: {'@type': 'Country', name: country.jsonLdCountryName},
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
      {jsonLd && <script type="application/ld+json">{JSON.stringify(jsonLd)}</script>}
    </Head>
  );
}

function LawMetaBubbles() {
  const {frontMatter: {law}, metadata} = useDoc();
  const stillAhead = useNotYet(law?.notYet?.from);
  if (!law) return null;

  const isRtl = countryForPath(metadata.permalink)?.dir === 'rtl';
  const tone = {'תקף': styles.active, 'בטל': styles.cancelled, 'פקע': styles.cancelled}[law.status] ?? '';
  return (
    <div className={`${styles.lawMeta} ${isRtl ? styles.lawMetaRtl : ''}`}>
      {[law.kind, law.year, law.category, law.ministry].filter(Boolean).map(text => (
        <span key={text} className={styles.bubble}>{text}</span>
      ))}
      {law.ended ? <EndedBadge label={law.ended.label} /> : law.notYet && stillAhead ? <NotYetBadge from={law.notYet.from} /> : law.temporary ? <LawBadge law={law} /> : law.status && <span className={`${styles.bubble} ${tone}`}>{law.status}</span>}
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
      {frontMatter.law?.notYet && <NotYetNotice {...frontMatter.law.notYet} />}
      {frontMatter.law?.ended && <EndedNotice {...frontMatter.law.ended} />}
      {frontMatter.law?.kind && (
        <EnabledBy
          kind={frontMatter.law.kind}
          laws={frontMatter.law.enabling}
          asOf={new Date(frontMatter.source_revised_at).toLocaleDateString('he-IL', {timeZone: 'UTC'})}
        />
      )}
      {frontMatter.regulations && <RegulationsOfLaw regulations={frontMatter.regulations} />}
      <OriginalTextWarning />
      <PendingAmendments />
      {/* Only the law itself is searched, not the notices around it. */}
      <div
        className={frontMatter.text_version === 'consolidated' ? 'law-consolidated' : undefined}
        data-pagefind-filter={frontMatter.law ? `type:${frontMatter.law.kind ? 'regulation' : 'law'}` : undefined}
        data-pagefind-body={frontMatter.law ? '' : undefined}>
        <Content {...props} />
      </div>
      <OglAttribution />
      <ConsolidatedAttribution />
    </>
  );
}
