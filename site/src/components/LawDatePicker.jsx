import React, {useEffect, useId, useRef, useState} from 'react';
import {useHistory, useLocation} from '@docusaurus/router';
import {FIRST_DAY, setLawDate, today, useLawDate, valid} from '../lawDate';
import {usePageWords} from '../usePageWords';
import {say} from '../words';
import styles from './lawDate.module.css';

const LOCALE = {he: 'he-IL', de: 'de-DE', en: 'en-GB'};
export const dayIn = (day, lang) => new Date(day).toLocaleDateString(LOCALE[lang] ?? LOCALE.en, {timeZone: 'UTC'});

/** Sets the day, and takes the one in the address away with it. */
export function useChooseDay() {
  const history = useHistory();
  const location = useLocation();
  return day => {
    const search = new URLSearchParams(location.search);
    if (search.has('date')) {
      search.delete('date');
      history.replace({...location, search: search.toString()});
    }
    setLawDate(day);
  };
}

/** The button in the top bar: laws as they stood on a day. */
export default function LawDatePicker() {
  const day = useLawDate();
  const choose = useChooseDay();
  const {lang, dir, words: {date: words}} = usePageWords();
  const [open, setOpen] = useState(false);
  const [typed, setTyped] = useState('');
  const box = useRef(null);
  const id = useId();

  useEffect(() => {
    if (!open) return undefined;
    setTyped(day ?? '');
    const away = e => { if (!box.current?.contains(e.target)) setOpen(false); };
    const key = e => { if (e.key === 'Escape') setOpen(false); };
    document.addEventListener('pointerdown', away);
    document.addEventListener('keydown', key);
    return () => {
      document.removeEventListener('pointerdown', away);
      document.removeEventListener('keydown', key);
    };
  }, [open, day]);

  const show = e => {
    e.preventDefault();
    choose(typed);
    setOpen(false);
  };
  return (
    <div className={styles.picker} ref={box} lang={lang} dir={dir} data-pagefind-ignore>
      <button
        type="button" className={`${styles.button} ${day ? styles.chosen : ''}`} aria-expanded={open} aria-controls={id}
        aria-label={day ? say(words.asOf, {day: dayIn(day, lang)}) : words.open} title={words.open} onClick={() => setOpen(!open)}>
        <svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round">
          <rect x="3" y="5" width="18" height="16" rx="2" /><path d="M3 10h18M8 3v4M16 3v4M12 13v3l2 1" />
        </svg>
        <span className={styles.label}>{day ? dayIn(day, lang) : words.today}</span>
      </button>
      {open && (
        <form className={styles.popup} id={id} onSubmit={show}>
          <label htmlFor={`${id}-day`}>{words.pick}</label>
          <div className={styles.row}>
            <input id={`${id}-day`} type="date" min={FIRST_DAY} max={today()} value={typed} required autoFocus onChange={e => setTyped(e.target.value)} />
            <button type="submit" disabled={!valid(typed)}>{words.show}</button>
          </div>
          <p>{words.help}</p>
          {day && <button type="button" className={styles.back} onClick={() => { choose(null); setOpen(false); }}>{words.back}</button>}
        </form>
      )}
    </div>
  );
}
