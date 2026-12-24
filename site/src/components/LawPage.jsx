import React from 'react';
import Head from '@docusaurus/Head';
import useDocusaurusContext from '@docusaurus/useDocusaurusContext';
import lawJsonLd from '../../scripts/law-json-ld';
import {countryForPath} from '../countryConfig';
import {CrossCheckBubble} from './CrossCheck';
import {EndedBadge, LawBadge, NotYetBadge, useNotYet} from './ForceStatus';
import styles from '../theme/DocItem/Content/styles.module.css';

// Parts shared by the pages Docusaurus builds (theme/DocItem/Content) and those of TextPage.jsx.

export const hebrewDate = value => new Date(value).toLocaleDateString('he-IL', {timeZone: 'UTC'});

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
      {!country.ready && <meta name="robots" content="noindex" />}
      {jsonLd && <script type="application/ld+json">{JSON.stringify(jsonLd)}</script>}
    </Head>
  );
}

export const Bubble = ({children}) => <span className={styles.bubble}>{children}</span>;
export const Bubbles = ({children}) => <div className={`${styles.lawMeta} ${styles.lawMetaRtl}`}>{children}</div>;

export function LawMetaBubbles({frontMatter: {law, crosscheck}, metadata}) {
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
      {crosscheck !== undefined && <CrossCheckBubble result={crosscheck} />}
    </div>
  );
}

// The search of the official gazette, on the site of the Ministry of Justice.
const GAZETTE = 'https://www.gov.il/he/departments/dynamiccollectors/gazette-official?skip=0';

// search: words of the tables of contents of the booklets of ספר החוקים.
const Official = ({search, children}) => (
  <p>
    זהו אינו נוסח רשמי. הנוסח המחייב הוא זה שפורסם{' '}
    <a href={search ? `${GAZETTE}&FolderType=1&DocSummary=${encodeURIComponent(search)}` : GAZETTE} target="_blank" rel="noopener noreferrer">
      {search ? 'ברשומות (החוברות של חוק זה)' : 'ברשומות'}
    </a>.{children}
  </p>
);

// On a page that holds the text as published, without later amendments.
export function OriginalWarning({title, note}) {
  return (
    <div className={styles.originalTextWarning} role="note" dir="rtl">
      <strong>שימו לב: {title}</strong> {note} אין להסתמך על דף זה כעל הדין הקיים.
    </div>
  );
}

export function MinistryAttribution({sourceUrl, sourceName}) {
  return (
    <div className={styles.oglAttribution} dir="rtl">
      <p>
        הנוסח מתוך <a href={sourceUrl} target="_blank" rel="noopener noreferrer">{sourceName}</a>,
        כפי שנשמר ב<a href="https://www.over.org.il" target="_blank" rel="noopener noreferrer">גרסאות לעם</a>. הטקסט הומר למבנה של Codex Civica.
      </p>
      <Official />
    </div>
  );
}

export function FileAttribution({sourceUrl, sourceName, children}) {
  return (
    <div className={styles.oglAttribution} dir="rtl">
      <p>
        הנוסח מתוך <a href={sourceUrl} target="_blank" rel="noopener noreferrer">הקובץ הרשמי</a> ({sourceName}).
        הטקסט הומר למבנה של Codex Civica.{children}
      </p>
      <Official />
    </div>
  );
}

export function WikisourceAttribution({sourceUrl, sourceName, revision, revised, search, children}) {
  return (
    <div className={styles.oglAttribution} dir="rtl">
      <p>
        נוסח משולב מתוך <a href={sourceUrl} target="_blank" rel="noopener noreferrer">{sourceName}</a>{' '}
        (גרסה {revision}, {revised}), ברישיון{' '}
        <a href="https://creativecommons.org/licenses/by-sa/4.0/deed.he" target="_blank" rel="license noopener noreferrer">
          CC BY-SA 4.0
        </a>
        . הטקסט הומר למבנה של Codex Civica, והדף מופץ באותו רישיון.
      </p>
      <Official search={search}>{children}</Official>
    </div>
  );
}
