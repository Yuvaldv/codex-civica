import React, {useEffect, useState} from 'react';
import {countryOf, useCountry, useWords} from '../countryConfig';
import {formatDay, say, wordsFor} from '../words';
import styles from './forceStatus.module.css';

// The page is built once and read later, so the day is checked again in the browser.
export function useNotYet(from) {
  const [notYet, setNotYet] = useState(true);
  useEffect(() => {
    if (from <= new Date().toISOString().slice(0, 10)) setNotYet(false);
  }, [from]);
  return notYet;
}

const Badge = ({ended, children}) => (
  <span className={ended ? `${styles.badge} ${styles.ended}` : styles.badge} data-pagefind-ignore="">{children}</span>
);

export function NotYetBadge({from, words}) {
  const own = useWords();
  return useNotYet(from) ? <Badge>{(words ?? own).status.notYet}</Badge> : null;
}

// Replaces <small> on a note such as "(החל מיום 27.1.2028):", see scripts/future-notes.js.
export function FutureNote({from, children}) {
  return <><NotYetBadge from={from} /> <small>{children}</small></>;
}

function Notice({ended, title, children}) {
  return (
    <div className={ended ? `${styles.notice} ${styles.ended}` : styles.notice} role="note" dir={useCountry()?.dir}>
      <strong>{title}</strong>{' '}{children}
    </div>
  );
}

export function NotYetNotice({from, partly}) {
  const country = useCountry();
  const {notices} = useWords();
  if (!useNotYet(from)) return null;
  return (
    <Notice title={notices.notYetTitle}>
      {say(notices.notYet, {day: formatDay(from, country)})}{partly && ` ${notices.partly}`}
    </Notice>
  );
}

export const EndedBadge = ({label}) => <Badge ended>{label}</Badge>;

/** kind: 'repealed' or 'expired', on the day `on` if it is known. `text`: other words than those of the country. */
export function EndedNotice({kind, on, note, text}) {
  const country = useCountry();
  const {notices} = useWords();
  return (
    <Notice ended title={notices[`${kind}Title`]}>
      {on ? say(notices.expiredOn, {day: formatDay(on, country)}) : text ?? notices[kind]}{note && ` ${note}`}
    </Notice>
  );
}

/** On a text that the site knows of and does not have. */
export function MissingBadge({words}) {
  const own = useWords();
  return <Badge>{(words ?? own).status.missing}</Badge>;
}

// The mark next to a law's name in lists, which may be of another country than the page.
export function LawBadge({law}) {
  const own = useWords();
  const words = law.country ? wordsFor(countryOf(law.country)) : own;
  const state = law.ended ? <EndedBadge label={law.ended} />
    : law.temporary ? <Badge>{words.status.temporary}</Badge>
      : law.notYet ? <NotYetBadge from={law.notYet.from} words={words} /> : null;
  // One with a `url` has no page here, only the official file.
  return law.missing || law.url ? <>{state} <MissingBadge words={words} /></> : state;
}
