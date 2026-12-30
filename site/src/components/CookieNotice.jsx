import React, {useEffect, useState} from 'react';
import {useLocation} from '@docusaurus/router';
import {WORDS} from '../words';
import styles from './cookieNotice.module.css';

const KEY = 'cookie-notice';

/** Says once that the site has no cookies. Drawn only in the browser, so it is not part of the text of any page. */
export default function CookieNotice() {
  const {pathname} = useLocation();
  const [shown, setShown] = useState(false);
  const [lang, setLang] = useState('en');
  useEffect(() => {
    try { setShown(!localStorage.getItem(KEY)); } catch { setShown(true); }
  }, []);
  useEffect(() => { // the page's own language, once its <html lang> is in place
    const read = () => setLang(document.documentElement.lang);
    read();
    const watch = new MutationObserver(read);
    watch.observe(document.documentElement, {attributeFilter: ['lang']});
    return () => watch.disconnect();
  }, [pathname]);
  if (!shown) return null;

  const words = (WORDS[lang] ?? WORDS.en).cookies;
  const close = () => {
    setShown(false);
    try { localStorage.setItem(KEY, '1'); } catch {}
  };
  return (
    <section className={styles.notice} aria-label={words.label} lang={lang} dir={lang === 'he' ? 'rtl' : 'ltr'} data-pagefind-ignore>
      <p>{words.text}</p>
      <button type="button" onClick={close}>{words.approve}</button>
    </section>
  );
}
