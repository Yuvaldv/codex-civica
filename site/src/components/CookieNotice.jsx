import React, {useEffect, useState} from 'react';
import {usePageWords} from '../usePageWords';
import styles from './cookieNotice.module.css';

const KEY = 'cookie-notice';

/** Says once that the site has no cookies. Drawn only in the browser, so it is not part of the text of any page. */
export default function CookieNotice() {
  const [shown, setShown] = useState(false);
  const {lang, dir, words: {cookies: words}} = usePageWords();
  useEffect(() => {
    try { setShown(!localStorage.getItem(KEY)); } catch { setShown(true); }
  }, []);
  if (!shown) return null;

  const close = () => {
    setShown(false);
    try { localStorage.setItem(KEY, '1'); } catch {}
  };
  return (
    <section className={styles.notice} aria-label={words.label} lang={lang} dir={dir} data-pagefind-ignore>
      <p>{words.text}</p>
      <button type="button" onClick={close}>{words.approve}</button>
    </section>
  );
}
