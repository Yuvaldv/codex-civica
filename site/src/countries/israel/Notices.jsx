import React from 'react';
import ISRAEL from '../israel.json';
import {formatDay} from '../../words';
import styles from '../../theme/DocItem/Content/styles.module.css';

// What is said on Israeli pages about their sources, and how far the text can be relied on.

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

// Israeli pages converted from the Knesset PDF of the original enacting bill carry
// the text as first enacted, NOT the law as it stands today. Say so on every such
// page until it is replaced by a consolidated text (text_version: consolidated).
export function OriginalTextWarning({frontMatter}) {
  if (!frontMatter.law_id) return null;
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
export function PendingAmendments({frontMatter}) {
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

export function ConsolidatedAttribution({frontMatter}) {
  if (frontMatter.text_version !== 'consolidated') return null;

  const {law_id, gazette, source_name, source_url, source_revision, source_revised_at} = frontMatter;
  return <WikisourceAttribution sourceName={source_name} sourceUrl={source_url} revision={source_revision}
    revised={formatDay(source_revised_at, ISRAEL)} search={gazette}>
    {law_id && <>
      {' '}כל הפרסומים והליכי החקיקה:{' '}
      <a href={`https://main.knesset.gov.il/apps/legislation/main/laws/${law_id}`} target="_blank" rel="noopener noreferrer">דף החוק באתר הכנסת</a>.
    </>}
  </WikisourceAttribution>;
}
