import React from 'react';
import {If, mark} from '../../components/mould';
import ISRAEL from '../israel.json';
import {formatDay} from '../../words';
import styles from '../../theme/DocItem/Content/styles.module.css';

// What is said on Israeli pages about their sources, and how far the text can be relied on.

// The search of the official gazette, on the site of the Ministry of Justice.
const GAZETTE = 'https://www.gov.il/he/departments/dynamiccollectors/gazette-official?skip=0';

// search: words of the tables of contents of the booklets of ספר החוקים. Without them there is no link: the search
// form alone would open empty.
const Official = ({search, children}) => (
  <p>
    זהו אינו נוסח רשמי. הנוסח המחייב הוא זה שפורסם{' '}
    {search
      ? <a href={`${GAZETTE}&FolderType=1&DocSummary=${encodeURIComponent(search)}`} target="_blank" rel="noopener noreferrer">ברשומות (החוברות של חוק זה)</a>
      : 'ברשומות'}.{children}
  </p>
);

const Files = ({title = 'הקובץ המקורי', children}) => <div className={`original-files ${styles.originalFiles}`} dir="rtl"><strong>{title}</strong>{children}</div>;
const File = ({url, kind, children}) => <a className={`file-${kind}`} href={url} target="_blank" rel="noopener noreferrer">{children}</a>;

/** The official files, on a page that is filled from a mould: `files` in site/scripts/countries/israel.js. */
export const OriginalFiles = () => (
  <If name="hasFiles">
    <Files title={<><If name="sourceOnly">מקור הנוסח</If><If name="hasOriginal">הקובץ המקורי</If></>}>{'@@each files@@'}<File url={mark('item.url')} kind={mark('item.kind')}>{mark('item.label')}</File>{'@@end files@@'}</Files>
  </If>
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

// Before the state was founded the laws came out in the gazette of the Mandate.
const gazetteOf = ({publication_date}) => (new Date(publication_date).getFullYear() < 1948 ? 'בעתון הרשמי' : 'בספר החוקים');

// On the page of a law that holds the text as first enacted, NOT the law as it stands today
// (text_version: as_enacted; pipeline/israel/original_laws.py).
export function OriginalTextWarning({frontMatter}) {
  if (frontMatter.text_version !== 'as_enacted') return null;
  const {publication_date, amendments} = frontMatter;
  const year = publication_date ? ` משנת ${new Date(publication_date).getFullYear()}` : '';

  return (
    <div className={styles.originalTextWarning} role="note" dir="rtl">
      <strong>שימו לב: זהו הנוסח המקורי{year}, כפי שפורסם {gazetteOf(frontMatter)}.</strong>{' '}
      {amendments ? (
        <>
          תיקונים שנעשו בחוק מאז אינם כלולים בדף זה, ואין להסתמך עליו כעל הדין הקיים. התיקונים:
          <ul>{amendments.map(({name, url}) => <li key={name}>{url ? <a href={url} target="_blank" rel="noopener noreferrer">{name}</a> : name}</li>)}</ul>
        </>
      ) : 'במרשם הכנסת לא רשומים תיקונים לחוק זה, אבל לא בדקנו זאת במקור נוסף.'}
    </div>
  );
}

export function CouncilBylaw({sourceUrl}) {
  return (
    <div className={styles.originalTextWarning} role="note" dir="rtl">
      <strong>שימו לב: הנוסח הוקלד מסריקה שבאתר המועצה, וייתכנו בו טעויות.</strong>{' '}
      לפני שמסתמכים עליו יש להשוות ל<a href={sourceUrl}>קובץ המקורי</a>.
    </div>
  );
}

export function NewerBylaw() {
  return (
    <div className={styles.originalTextWarning} role="note" dir="rtl">
      <strong>שימו לב: פורסם חוק עזר חדש, שקובע שחוק עזר זה בטל.</strong>{' '}הקישור אליו נמצא בתחתית הדף.
    </div>
  );
}

// On a bylaw taken from its booklet (pipeline/israel/municipal_gazette.py).
export function OriginalBylawWarning({day, later}) {
  return (
    <div className={styles.originalTextWarning} role="note" dir="rtl">
      <strong>שימו לב: זהו הנוסח המקורי, כפי שפורסם ברשומות ביום {day}.</strong>{' '}
      תיקונים שנעשו מאז אינם כלולים בדף זה.{later}
    </div>
  );
}

export function OriginalTextAttribution({frontMatter}) {
  if (frontMatter.text_version !== 'as_enacted') return null;
  return <>
    <Files><File url={frontMatter.source_url} kind="pdf">{frontMatter.title} (PDF)</File></Files>
    <FileAttribution sourceUrl={frontMatter.source_url} sourceName={gazetteOf(frontMatter) === 'בעתון הרשמי' ? 'העתון הרשמי, מאתר הכנסת' : 'ספר החוקים, מאתר הכנסת'}>
      {frontMatter.scanned && ' הטקסט זוהה אוטומטית מתוך סריקה והושווה לה, וייתכן שנותרו בו טעויות.'}{' '}
      כל הפרסומים והליכי החקיקה:{' '}
      <a href={`https://main.knesset.gov.il/apps/legislation/main/laws/${frontMatter.law_id}`} target="_blank" rel="noopener noreferrer">דף החוק באתר הכנסת</a>.
    </FileAttribution>
  </>;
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
