import React from 'react';
import Content from '@theme-original/DocItem/Content';
import {useDoc} from '@docusaurus/plugin-content-docs/client';
import {countryForPath} from '../../../countryConfig';
import {EndedNotice, NotYetNotice} from '../../../components/ForceStatus';
import {LawMetaBubbles, LawSeoHead, WikisourceAttribution, hebrewDate} from '../../../components/LawPage';
import {CrossCheck} from '../../../components/CrossCheck';
import {RegulationsOfLaw} from '../../../components/Regulations';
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

  const {law_id, gazette, source_name, source_url, source_revision, source_revised_at} = frontMatter;
  return <WikisourceAttribution sourceName={source_name} sourceUrl={source_url} revision={source_revision}
    revised={hebrewDate(source_revised_at)} search={gazette}>
    {law_id && <>
      {' '}כל הפרסומים והליכי החקיקה:{' '}
      <a href={`https://main.knesset.gov.il/apps/legislation/main/laws/${law_id}`} target="_blank" rel="noopener noreferrer">דף החוק באתר הכנסת</a>.
    </>}
  </WikisourceAttribution>;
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
  const {frontMatter, metadata} = useDoc();
  if (metadata.id === 'page') return <Content {...props} />; // the mould of TextPage.jsx
  const ready = countryForPath(metadata.permalink)?.ready;
  return (
    <>
      {ready === false && (
        <div className={styles.originalTextWarning} role="note" dir="ltr">
          <strong>Draft.</strong> This country is still being prepared. Its laws may be missing or incomplete.
        </div>
      )}
      <LawSeoHead frontMatter={frontMatter} metadata={metadata} />
      <LawMetaBubbles frontMatter={frontMatter} metadata={metadata} />
      {frontMatter.law?.notYet && <NotYetNotice {...frontMatter.law.notYet} />}
      {frontMatter.law?.ended && <EndedNotice {...frontMatter.law.ended} />}
      {frontMatter.regulations && <RegulationsOfLaw regulations={frontMatter.regulations} />}
      <OriginalTextWarning />
      <PendingAmendments />
      {/* Only the law itself is searched, not the notices around it. */}
      <div
        className={frontMatter.text_version === 'consolidated' ? 'law-consolidated' : undefined}
        data-pagefind-filter={frontMatter.law ? 'type:law' : undefined}
        data-pagefind-body={frontMatter.law && ready ? '' : undefined}>
        <Content {...props} />
      </div>
      {frontMatter.crosscheck !== undefined && <CrossCheck result={frontMatter.crosscheck} />}
      <OglAttribution />
      <ConsolidatedAttribution />
    </>
  );
}
