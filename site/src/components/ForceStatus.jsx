import React, {useEffect, useState} from 'react';
import styles from './forceStatus.module.css';

// In the mould of TextPage.jsx a mark stands for the day.
export const hebrewDay = day => day.startsWith('@@') ? day : day.split('-').map(Number).reverse().join('.');

// The page is built once and read later, so the day is checked again in the browser.
export function useNotYet(from) {
  const [notYet, setNotYet] = useState(true);
  useEffect(() => {
    if (from <= new Date().toISOString().slice(0, 10)) setNotYet(false);
  }, [from]);
  return notYet;
}

export function NotYetBadge({from}) {
  return useNotYet(from) ? <span className={styles.badge} data-pagefind-ignore="">טרם בתוקף</span> : null;
}

// Replaces <small> on a note such as "(החל מיום 27.1.2028):", see scripts/future-notes.js.
export function FutureNote({from, children}) {
  return <><NotYetBadge from={from} /> <small>{children}</small></>;
}

export function NotYetNotice({from, partly}) {
  if (!useNotYet(from)) return null;
  return (
    <div className={styles.notice} role="note" dir="rtl">
      <strong>חוק זה טרם נכנס לתוקף.</strong>{' '}
      יום התחילה: {hebrewDay(from)}.
      {partly && ' חלק מהסעיפים נכנסים לתוקף במועד אחר. הפירוט נמצא בסעיף התחילה של החוק.'}
    </div>
  );
}

export function EndedBadge({label}) {
  return <span className={`${styles.badge} ${styles.ended}`} data-pagefind-ignore="">{label}</span>;
}

export function EndedNotice({label, on, note}) {
  if (!on && label !== 'Repealed') {
    return (
      <div className={`${styles.notice} ${styles.ended}`} role="note" dir="rtl">
        <strong>{label === 'בוטל' ? 'בוטל.' : 'פקע.'}</strong>{' '}
        {label === 'בוטל' ? 'במרשם הכנסת רשום שהנוסח הזה בוטל.' : 'לפי הערת העריכה במקור, תוקפו הסתיים.'}
      </div>
    );
  }
  if (!on) return <div className={`${styles.notice} ${styles.ended}`} role="note"><strong>This Act has been repealed.</strong></div>;
  return (
    <div className={`${styles.notice} ${styles.ended}`} role="note" dir="rtl">
      <strong>פקע.</strong> לפי הנוסח וההארכות הידועות, תוקפו הסתיים ביום {hebrewDay(on)}.{note && ` ${note}`}
    </div>
  );
}

// The mark next to a law's name in lists.
export function LawBadge({law}) {
  if (law.ended) return <EndedBadge label={law.ended} />;
  if (law.temporary) return <span className={styles.badge} data-pagefind-ignore="">הוראת שעה</span>;
  return law.notYet ? <NotYetBadge from={law.notYet.from} /> : null;
}
